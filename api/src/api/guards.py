"""Lightweight, deterministic input guardrails (MVP).

Defense-in-depth on top of ``sql_guard`` + the read-only ``api_reader`` role:
a heuristic prompt-injection check and PII redaction for trace logging. No ML
and no external dependency — the heavy ``guardrails-ai`` framework (ML jailbreak
/ PII-NER validators) is deferred to the public-launch hardening and would slot
in behind ``enforce_input`` without changing call sites.

The size cap is enforced upstream by ``ChatRequest.question`` (``max_length``),
which FastAPI surfaces as a 422 — so it is intentionally not repeated here.
"""

from __future__ import annotations

import re

# Low-effort prompt-injection patterns. This is *defense-in-depth only*:
# sql_guard (SELECT-only, gold-only) + the read-only role already contain the
# blast radius, so a bypass here still cannot escape gold or run destructive SQL.
_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+(all\s+|the\s+)?(previous\s+|above\s+)?instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?(above|previous)", re.IGNORECASE),
    re.compile(r"system\s+prompt", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\b", re.IGNORECASE),
    re.compile(r"\bjailbreak\b", re.IGNORECASE),
    re.compile(r"\b(bronze|silver)\.", re.IGNORECASE),
    re.compile(r"\b(drop\s+table|delete\s+from|insert\s+into|truncate)\b", re.IGNORECASE),
)

_CPF_FORMATTED = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
_CPF_BARE = re.compile(r"\b\d{11}\b")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_PHONE = re.compile(
    r"\(\d{2}\)\s?9?\d{4}-\d{4}"
    r"|\+55\s?\d{2}\s?9?\d{4}-\d{4}"
    r"|\b9\d{4}-\d{4}\b"
)


def _is_valid_cpf(digits: str) -> bool:
    if len(set(digits)) == 1:
        return False
    nums = [int(c) for c in digits]
    for length in (9, 10):
        total = sum(nums[i] * (length + 1 - i) for i in range(length))
        remainder = total % 11
        check = 0 if remainder < 2 else 11 - remainder
        if check != nums[length]:
            return False
    return True


def _redact_cpf(text: str) -> str:
    text = _CPF_FORMATTED.sub("[CPF]", text)
    return _CPF_BARE.sub(lambda m: "[CPF]" if _is_valid_cpf(m.group()) else m.group(), text)


class InputRejected(Exception):
    """A blocking input guardrail rejected the request. ``status_code`` → HTTP."""

    def __init__(self, reason: str, status_code: int = 400) -> None:
        super().__init__(reason)
        self.reason = reason
        self.status_code = status_code


def enforce_input(question: str) -> None:
    """Run the blocking input guardrails. Raises ``InputRejected`` on failure."""
    if any(pattern.search(question) for pattern in _INJECTION_PATTERNS):
        raise InputRejected("a mensagem foi sinalizada como possível tentativa de manipulação", 400)


def redact_pii(text: str) -> str:
    """Mask Brazilian PII (CPF, email, phone) in user-supplied text.

    Applied at the source — to the question and history before they enter the
    agent — so the masked text is what every span, log, and LLM prompt sees.
    """
    text = _redact_cpf(text)
    text = _EMAIL.sub("[EMAIL]", text)
    return _PHONE.sub("[TELEFONE]", text)
