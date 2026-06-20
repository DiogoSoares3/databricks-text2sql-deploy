"""Unit tests for prompt rendering: [[USER]] split, blank defaults, history window."""

from __future__ import annotations

from dataclasses import dataclass

from api.agent.prompts import format_recent_history, render_prompt


@dataclass
class _Turn:
    role: str
    content: str


def test_render_splits_system_and_user_on_marker() -> None:
    template = "Schema:\n{schema}\n[[USER]]\nQ: {question}"
    system, user = render_prompt(template, schema="gold.t", question="quantos?")
    assert system == "Schema:\ngold.t"
    assert user == "Q: quantos?"


def test_render_without_marker_is_all_user() -> None:
    system, user = render_prompt("Just answer {question}", question="oi")
    assert system == ""
    assert user == "Just answer oi"


def test_missing_placeholder_renders_empty_not_keyerror() -> None:
    system, user = render_prompt("a={a} b={b}", a="x")
    assert user == "a=x b="


def test_history_window_keeps_last_n() -> None:
    turns = [_Turn("user", f"q{i}") for i in range(10)]
    out = format_recent_history(turns, max_turns=3)
    assert out == "user: q7\nuser: q8\nuser: q9"


def test_empty_history_renders_placeholder() -> None:
    assert format_recent_history([], max_turns=6) == "(vazio)"


def test_zero_window_renders_placeholder() -> None:
    turns = [_Turn("user", "q")]
    assert format_recent_history(turns, max_turns=0) == "(vazio)"
