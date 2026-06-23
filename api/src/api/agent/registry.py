"""Idempotent seeding of the MLflow Prompt Registry + LLM judges."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import mlflow
import mlflow.genai as genai

from api.agent.prompts import fetch_prompt, iter_repo_prompts
from api.config import Settings
from api.services.databricks_auth import serving_base_url
from api.services.evaluation import JUDGE_METRICS

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RegisterReport:
    registered: int
    skipped: int


def _production_template(name: str) -> str | None:
    try:
        return mlflow.genai.load_prompt(f"prompts:/{name}@production").template
    except Exception:
        return None


def register_prompts() -> RegisterReport:
    registered = skipped = 0
    for name, description, template in iter_repo_prompts():
        try:
            current = _production_template(name)
            if current is not None and current.strip() == template.strip():
                logger.info("unchanged %s — skipping", name)
                skipped += 1
                continue

            prompt = mlflow.genai.register_prompt(
                name=name,
                template=template,
                commit_message=description or "seed from repo",
            )
            try:
                mlflow.genai.set_prompt_alias(name=name, alias="production", version=prompt.version)
            except Exception as exc:
                logger.warning("set_prompt_alias failed for %s: %s", name, exc)
            logger.info("registered %s @ v%s", name, prompt.version)
            registered += 1
        except Exception as exc:
            logger.error("failed to register %s: %s", name, exc)

    logger.info("prompts done — %d registered, %d unchanged", registered, skipped)
    return RegisterReport(registered=registered, skipped=skipped)


_INPUT_FIELDS = {"question", "history"}


def _instructions_from_prompt(prompt_name: str, fields: tuple[str, ...]) -> str:
    """Derive make_judge instructions from a rubric: keep the criteria + scale,
    drop the JSON directive and ``[[USER]]`` block, point at inputs/outputs."""
    system = fetch_prompt(prompt_name, alias="production").split("[[USER]]", 1)[0]
    criteria = "\n".join(
        line for line in system.splitlines() if "JSON" not in line and "{{" not in line
    ).strip()

    refs = []
    in_fields = [f for f in fields if f in _INPUT_FIELDS]
    out_fields = [f for f in fields if f not in _INPUT_FIELDS]
    if in_fields:
        refs.append(f"{{{{ inputs }}}} (campos: {', '.join(in_fields)})")
    if out_fields:
        refs.append(f"{{{{ outputs }}}} (campos: {', '.join(out_fields)})")
    return f"{criteria}\n\nOs dados a avaliar estão em {' e '.join(refs)}."


def _current_instructions(experiment_id: str, name: str) -> str | None:
    try:
        scorer = genai.get_scorer(experiment_id=experiment_id, name=name)
        return getattr(scorer, "instructions", None)
    except Exception:
        return None


def register_judges(settings: Settings) -> RegisterReport:
    """Register the three LLM judges derived from the judge prompts. Idempotent;
    soft-skips when judging is disabled or the experiment does not yet exist."""
    if not settings.judge.enabled:
        logger.warning("JUDGE_LLM_ENDPOINT is unset — skipping judge registration.")
        return RegisterReport(0, 0)

    exp = mlflow.get_experiment_by_name(settings.mlflow_experiment)
    if exp is None:
        logger.warning("experiment %s not found — skipping judges", settings.mlflow_experiment)
        return RegisterReport(0, 0)

    base_url = serving_base_url(settings.databricks_host)
    model = f"openai:/{settings.judge.llm_endpoint}"
    inference_params = (
        {"temperature": settings.judge.temperature}
        if settings.judge.temperature is not None
        else None
    )
    descriptions = {name: desc for name, desc, _ in iter_repo_prompts()}

    registered = skipped = 0
    for metric, prompt_name, fields in JUDGE_METRICS:
        name = f"judge_{metric}"
        instructions = _instructions_from_prompt(prompt_name, fields)

        current = _current_instructions(exp.experiment_id, name)
        if current is not None and current.strip() == instructions.strip():
            logger.info("unchanged %s — skipping", name)
            skipped += 1
            continue

        description = f"{descriptions.get(prompt_name, '')} (derivado de {prompt_name}@production)"
        judge = genai.make_judge(
            name=name,
            instructions=instructions,
            description=description,
            model=model,
            base_url=base_url,
            feedback_value_type=int,
            inference_params=inference_params,
        )
        judge.register(experiment_id=exp.experiment_id)
        logger.info("registered %s from %s@production", name, prompt_name)
        registered += 1

    logger.info("judges done — %d registered, %d unchanged", registered, skipped)
    return RegisterReport(registered=registered, skipped=skipped)


def start_monitoring(settings: Settings) -> int:
    """Schedule the registered judges as online scorers (native production
    monitoring). Each runs server-side on a sample of the served endpoint's
    traces — this is the online path that replaced the hand-rolled
    ``schedule_evaluation``. Idempotent; soft-skips when judging is disabled or
    the feature is unavailable (e.g. Free Edition), so it never breaks a deploy.
    """
    from mlflow.genai.scorers import ScorerSamplingConfig, get_scorer

    if not settings.judge.enabled:
        logger.warning("JUDGE_LLM_ENDPOINT is unset — skipping online monitoring.")
        return 0
    exp = mlflow.get_experiment_by_name(settings.mlflow_experiment)
    if exp is None:
        logger.warning("experiment %s not found — skipping monitoring", settings.mlflow_experiment)
        return 0

    config = ScorerSamplingConfig(sample_rate=settings.judge.sample_rate)
    started = 0
    for metric, _, _ in JUDGE_METRICS:
        name = f"judge_{metric}"
        try:
            get_scorer(experiment_id=exp.experiment_id, name=name).start(sampling_config=config)
            logger.info("started online scorer %s @ sample_rate=%s", name, config.sample_rate)
            started += 1
        except Exception as exc:
            logger.warning("could not start online scorer %s: %s", name, exc)

    logger.info("online monitoring — %d scorer(s) scheduled", started)
    return started
