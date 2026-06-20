"""Deterministic matplotlib chart rendering for the agent.

Four chart kinds: ``bar``, ``horizontal_bar``, ``line``, ``scatter``.
Each takes a list of row dicts (the SQL result set) plus a ``ChartSpec``
describing which columns to plot, and returns a base64 PNG data URL.

The base64 helper is also imported by ``services/chat_mock.py`` so the mock
and the agent share rendering plumbing.
"""

from __future__ import annotations

import base64
import datetime
import io
import numbers
import re
from dataclasses import dataclass
from typing import Any, Literal

from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

ChartKind = Literal["bar", "horizontal_bar", "line", "scatter"]


@dataclass(frozen=True)
class ChartSpec:
    kind: ChartKind
    x: str
    y: str
    title: str = ""
    size_by: str | None = None


def new_figure(figsize: tuple[float, float]) -> tuple[Figure, Axes]:
    figure = Figure(figsize=figsize)
    FigureCanvasAgg(figure)
    return figure, figure.subplots()


def render_png_data_url(figure: Figure) -> str:
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=120, bbox_inches="tight", facecolor="white")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _column(rows: list[dict[str, Any]], key: str) -> list[Any]:
    return [r[key] for r in rows]


def _bar(rows: list[dict[str, Any]], spec: ChartSpec) -> str:
    categories = _column(rows, spec.x)
    values = _column(rows, spec.y)
    figure, axes = new_figure((7, 4))
    axes.bar([str(c) for c in categories], values, color="#3b6bd6")
    axes.set_title(spec.title)
    axes.set_xlabel(spec.x)
    axes.set_ylabel(spec.y)
    axes.tick_params(axis="x", rotation=20)
    return render_png_data_url(figure)


def _horizontal_bar(rows: list[dict[str, Any]], spec: ChartSpec) -> str:
    categories = [str(c) for c in _column(rows, spec.x)]
    values = _column(rows, spec.y)
    figure, axes = new_figure((7, max(4, 0.3 * len(categories))))
    axes.barh(categories, values, color="#3b6bd6")
    axes.invert_yaxis()
    axes.set_title(spec.title)
    axes.set_xlabel(spec.y)
    axes.set_ylabel(spec.x)
    return render_png_data_url(figure)


def _line(rows: list[dict[str, Any]], spec: ChartSpec) -> str:
    xs = _column(rows, spec.x)
    ys = _column(rows, spec.y)
    figure, axes = new_figure((7, 4))
    axes.plot(xs, ys, marker="o", color="#3b6bd6")
    axes.set_title(spec.title)
    axes.set_xlabel(spec.x)
    axes.set_ylabel(spec.y)
    axes.grid(True, alpha=0.3)
    return render_png_data_url(figure)


def _scatter(rows: list[dict[str, Any]], spec: ChartSpec) -> str:
    xs = _column(rows, spec.x)
    ys = _column(rows, spec.y)
    sizes = None
    if spec.size_by:
        raw = _column(rows, spec.size_by)
        lo, hi = min(raw), max(raw)
        spread = (hi - lo) or 1
        sizes = [20 + 180 * (v - lo) / spread for v in raw]
    figure, axes = new_figure((7, 5))
    axes.scatter(xs, ys, s=sizes, alpha=0.7, color="#3b6bd6")
    axes.set_title(spec.title)
    axes.set_xlabel(spec.x)
    axes.set_ylabel(spec.y)
    axes.grid(True, alpha=0.3)
    return render_png_data_url(figure)


_RENDERERS = {
    "bar": _bar,
    "horizontal_bar": _horizontal_bar,
    "line": _line,
    "scatter": _scatter,
}


def render(rows: list[dict[str, Any]], spec: ChartSpec) -> str:
    return _RENDERERS[spec.kind](rows, spec)


# ── Chart selection ──────────────────────────────────────────────────────────
# Heuristics that pick a ChartSpec (or None) for a result set, by classifying
# each column as datelike / numeric / categorical / identifier and matching the
# row count to a chart kind. Used by the agent's decide_chart node.

_DATE_KEY_HINT = re.compile(r"^(ano|year|date|dt|mes|month|data)", re.IGNORECASE)
_ID_KEY_HINT = re.compile(r"(^|_)(id|ids|cod|codigo|cnpj|cpf)($|_)", re.IGNORECASE)


def _varies(rows: list[dict], key: str) -> bool:
    return len({r[key] for r in rows if r[key] is not None}) > 1


def _classify_column(rows: list[dict], key: str) -> str:
    sample = next((r[key] for r in rows if r[key] is not None), None)
    if sample is None:
        return "empty"
    if _ID_KEY_HINT.search(key):
        return "identifier"
    if isinstance(sample, (datetime.date, datetime.datetime)):
        return "datelike"
    if _DATE_KEY_HINT.match(key):
        return "datelike"
    if isinstance(sample, bool):
        return "categorical"
    if isinstance(sample, numbers.Number):
        return "numeric"
    return "categorical"


def pick_spec(rows: list[dict]) -> ChartSpec | None:
    if not rows or len(rows) < 2:
        return None
    keys = list(rows[0].keys())
    if len(keys) < 2:
        return None

    kinds = {k: _classify_column(rows, k) for k in keys}
    datelike = [k for k, v in kinds.items() if v == "datelike"]
    numeric = [k for k, v in kinds.items() if v == "numeric" and _varies(rows, k)]
    categorical = [k for k, v in kinds.items() if v == "categorical"]

    if datelike and numeric and len(rows) <= 30:
        return ChartSpec(kind="line", x=datelike[0], y=numeric[0])

    if categorical and numeric:
        if len(rows) <= 12:
            return ChartSpec(kind="bar", x=categorical[0], y=numeric[0])
        if len(rows) <= 30:
            return ChartSpec(kind="horizontal_bar", x=categorical[0], y=numeric[0])

    if len(numeric) >= 2 and not datelike and len(rows) >= 10:
        size_by = numeric[2] if len(numeric) >= 3 else None
        return ChartSpec(kind="scatter", x=numeric[0], y=numeric[1], size_by=size_by)

    return None
