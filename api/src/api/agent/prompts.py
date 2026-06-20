"""Prompt loading with MLflow Prompt Registry + repo-file fallback.

Source of truth pre-registry: ``api/src/api/agent/prompts/*.md`` with a small
YAML-ish frontmatter (``name`` / ``description``).

At runtime ``fetch_prompt(name)`` first tries the registry; on any failure it
falls back to the repo file so the agent still runs in dev without MLflow.
A small TTL cache avoids hammering the registry on every request.
"""

from __future__ import annotations

import logging
import os
import re
import time
from pathlib import Path

from api.models.chat import ChatTurn

logger = logging.getLogger(__name__)

_PROMPT_DIR = Path(__file__).parent / "prompts"
_CACHE_TTL_SECONDS = 300
_cache: dict[str, tuple[float, str]] = {}


def prompt_alias() -> str:
    """Registry alias that prompts resolve to. Defaults to ``production``; set
    ``PROMPT_ALIAS`` to point an eval run at a candidate prompt without flipping
    the production alias — the basis for offline prompt A/B."""
    return os.getenv("PROMPT_ALIAS", "production")


def _load_repo_file(prompt_name: str) -> str:
    """Find a prompts/*.md whose frontmatter name matches and return its body."""
    for path in _PROMPT_DIR.glob("*.md"):
        text = path.read_text()
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, flags=re.DOTALL)
        if not match:
            continue
        frontmatter, body = match.group(1), match.group(2).lstrip("\n")
        name_match = re.search(r"^name:\s*(.+)$", frontmatter, flags=re.MULTILINE)
        if name_match and name_match.group(1).strip() == prompt_name:
            return body
    raise FileNotFoundError(f"no repo prompt file matches name={prompt_name!r}")


def _load_from_registry(prompt_name: str, alias: str) -> str | None:
    try:
        import mlflow
    except ImportError:
        return None
    try:
        prompt = mlflow.genai.load_prompt(f"prompts:/{prompt_name}@{alias}")
        return prompt.template
    except Exception as exc:  # registry not configured, prompt not registered, network down
        logger.debug("prompt registry miss for %s@%s: %s", prompt_name, alias, exc)
        return None


def fetch_prompt(name: str, *, alias: str | None = None) -> str:
    """Load a prompt template. ``alias`` defaults to ``prompt_alias()`` (the
    PROMPT_ALIAS env, ``production`` by default). Pass ``alias="production"``
    explicitly for the judge rubrics so the eval instrument stays fixed while an
    agent-prompt A/B varies the rest."""
    alias = alias or prompt_alias()
    key = f"{name}@{alias}"
    now = time.monotonic()
    cached = _cache.get(key)
    if cached and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]

    template = _load_from_registry(name, alias)
    if template is None:
        template = _load_repo_file(name)

    _cache[key] = (now, template)
    return template


_ROLE_SPLIT = "[[USER]]"


class _BlankDefault(dict):
    """Mapping for ``str.format_map`` that renders unknown placeholders as empty.

    A registered prompt can gain a placeholder the calling code doesn't pass
    (e.g. a new ``{history}`` field shipped ahead of the code that supplies it).
    With ``str.format`` that raises ``KeyError`` mid-request and silently drops
    the call — the skew that once killed online judges. Here the section renders
    empty and we log it, so the agent degrades gracefully and the gap is visible.
    """

    def __missing__(self, key: str) -> str:
        logger.warning("prompt placeholder %r not supplied — rendering empty", key)
        return ""


def render_prompt(template: str, **fields: object) -> tuple[str, str]:
    """Render a prompt template into a ``(system, user)`` pair.

    A ``[[USER]]`` marker splits the template: everything before it is the
    ``system`` text, everything after is the ``user`` text. Keeping the static
    instructions/schema in ``system`` yields a byte-identical prefix across
    requests, which is exactly what provider prompt caches (OpenAI/Gemini
    automatic caching) key on — the volatile history/question land in the user
    text and only bust the suffix. Without the marker the whole rendered
    template is the user text and ``system`` is empty.
    """
    rendered = template.format_map(_BlankDefault(fields))
    if _ROLE_SPLIT in rendered:
        system, user = rendered.split(_ROLE_SPLIT, 1)
        return system.strip(), user.strip()
    return "", rendered.strip()


def format_recent_history(history: list[ChatTurn], max_turns: int) -> str:
    recent = history[-max_turns:] if max_turns > 0 else []
    return "\n".join(f"{t.role}: {t.content}" for t in recent) or "(vazio)"


def iter_repo_prompts() -> list[tuple[str, str, str]]:
    """Yields ``(name, description, body)`` for every prompt file. Used by the seed script."""
    out: list[tuple[str, str, str]] = []
    for path in sorted(_PROMPT_DIR.glob("*.md")):
        text = path.read_text()
        match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, flags=re.DOTALL)
        if not match:
            continue
        frontmatter, body = match.group(1), match.group(2).lstrip("\n")
        name = re.search(r"^name:\s*(.+)$", frontmatter, flags=re.MULTILINE)
        desc = re.search(r"^description:\s*(.+)$", frontmatter, flags=re.MULTILINE)
        if name:
            out.append((name.group(1).strip(), desc.group(1).strip() if desc else "", body))
    return out
