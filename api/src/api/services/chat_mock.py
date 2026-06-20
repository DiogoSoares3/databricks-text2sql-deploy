"""Mock chat agent. Returns canned answers and optional base64 PNG charts.

Replace with the real text-to-SQL agent once the gold layer has data.
"""

import asyncio
import logging
import random
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from api.agent.charting import new_figure, render_png_data_url
from api.models.chat import ChatResponse, ChatTurn

logger = logging.getLogger(__name__)

_MOCK_LATENCY_RANGE_SECONDS = (0.3, 0.9)


@dataclass(frozen=True)
class _Scenario:
    keywords: tuple[str, ...]
    build: Callable[[], ChatResponse]


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")


def _bar_chart_matriculas() -> str:
    municipios = ["Vitória", "Vila Velha", "Serra", "Cariacica", "Linhares"]
    totais = [48230, 71540, 92110, 64880, 39725]
    figure, axes = new_figure((7, 4))
    axes.bar(municipios, totais, color="#3b6bd6")
    axes.set_title("Matrículas por município — 2024 (mock)")
    axes.set_ylabel("Total de matrículas")
    axes.tick_params(axis="x", rotation=20)
    for index, value in enumerate(totais):
        axes.text(
            index, value, f"{value:,}".replace(",", "."), ha="center", va="bottom", fontsize=9
        )
    return render_png_data_url(figure)


def _line_chart_ideb() -> str:
    anos = [2017, 2019, 2021, 2023]
    series = {
        "Anos iniciais": [5.8, 6.0, 5.9, 6.2],
        "Anos finais": [4.4, 4.6, 4.5, 4.8],
        "Ensino médio": [3.8, 4.0, 4.1, 4.3],
    }
    figure, axes = new_figure((7, 4))
    for label, values in series.items():
        axes.plot(anos, values, marker="o", label=label)
    axes.set_title("IDEB do Espírito Santo por etapa (mock)")
    axes.set_xlabel("Ano")
    axes.set_ylabel("Nota IDEB")
    axes.set_xticks(anos)
    axes.legend()
    axes.grid(True, alpha=0.3)
    return render_png_data_url(figure)


def _pie_chart_distribuicao() -> str:
    labels = ["Rede municipal", "Rede estadual", "Rede privada", "Rede federal"]
    sizes = [52, 28, 18, 2]
    figure, axes = new_figure((6, 5))
    axes.pie(
        sizes,
        labels=labels,
        autopct="%1.0f%%",
        startangle=90,
        colors=["#3b6bd6", "#5a8de2", "#9ab9ee", "#c8d9f4"],
    )
    axes.set_title("Distribuição de matrículas por rede (mock)")
    return render_png_data_url(figure)


def _matriculas_response() -> ChatResponse:
    return ChatResponse(
        answer=(
            "Considerando os dados mockados, os cinco municípios com mais matrículas em 2024 "
            "são Serra, Vila Velha, Cariacica, Vitória e Linhares. Serra lidera com cerca de "
            "92 mil matrículas, seguida por Vila Velha com 71 mil."
        ),
        chart=_bar_chart_matriculas(),
        sql=(
            "SELECT municipio, SUM(total_matriculas) AS total\n"
            "FROM gold.gold_matriculas_por_municipio\n"
            "WHERE ano = 2024\n"
            "GROUP BY municipio\n"
            "ORDER BY total DESC\n"
            "LIMIT 5;"
        ),
    )


def _ideb_response() -> ChatResponse:
    return ChatResponse(
        answer=(
            "O IDEB do Espírito Santo apresenta tendência de alta nas três etapas avaliadas. "
            "Os anos iniciais saíram de 5.8 (2017) para 6.2 (2023). O ensino médio é o que mais "
            "cresce em ritmo relativo, indo de 3.8 para 4.3 no mesmo período."
        ),
        chart=_line_chart_ideb(),
        sql=(
            "SELECT ano, etapa, nota\n"
            "FROM gold.gold_ideb_por_etapa\n"
            "WHERE uf = 'ES'\n"
            "ORDER BY etapa, ano;"
        ),
    )


def _distribuicao_response() -> ChatResponse:
    return ChatResponse(
        answer=(
            "A rede municipal concentra a maior parte das matrículas no estado (cerca de 52%), "
            "seguida pela rede estadual (28%) e pela rede privada (18%). A rede federal responde "
            "por aproximadamente 2% do total."
        ),
        chart=_pie_chart_distribuicao(),
        sql=(
            "SELECT rede, ROUND(100.0 * SUM(matriculas) / SUM(SUM(matriculas)) OVER (), 1) AS pct\n"
            "FROM gold.gold_matriculas_por_rede\n"
            "GROUP BY rede;"
        ),
    )


def _platform_overview_response() -> ChatResponse:
    return ChatResponse(
        answer=(
            "A plataforma é dividida em três camadas: ingestão (carrega CSVs brutos no schema "
            "bronze), transformação (dbt promove os dados para silver e gold) e consulta (uma "
            "API conversacional traduz perguntas em SQL contra o gold). Esta resposta é mockada — "
            "ainda não há dados reais na camada gold."
        ),
        chart=None,
        sql=None,
    )


def _pipeline_status_response() -> ChatResponse:
    return ChatResponse(
        answer=(
            "Hoje o principal gargalo é a ausência de modelos na camada gold — o pipeline carrega "
            "raw para bronze, mas as transformações silver e gold ainda não estão implementadas. "
            "Esta resposta é mockada e não consulta a base."
        ),
        chart=None,
        sql=None,
    )


def _generic_response() -> ChatResponse:
    return ChatResponse(
        answer=(
            "Ainda não tenho dados reais para responder com precisão — esta é uma resposta "
            "mockada para validar a interface. Quando a camada gold estiver disponível, "
            "consultarei os dados e devolverei uma resposta fundamentada."
        ),
        chart=None,
        sql=None,
    )


_SCENARIOS: tuple[_Scenario, ...] = (
    _Scenario(
        ("matricula", "matriculas", "aluno", "alunos", "municipio", "municipios"),
        _matriculas_response,
    ),
    _Scenario(("ideb", "nota", "notas", "desempenho", "avaliacao"), _ideb_response),
    _Scenario(
        ("rede", "distribuicao", "privada", "estadual", "federal", "municipal"),
        _distribuicao_response,
    ),
    _Scenario(
        ("plataforma", "arquitetura", "visao", "resumo", "projeto"), _platform_overview_response
    ),
    _Scenario(
        ("gargalo", "problema", "pipeline", "status", "etl", "elt"), _pipeline_status_response
    ),
)


async def generate_mock_response(question: str, history: list[ChatTurn]) -> ChatResponse:
    await asyncio.sleep(random.uniform(*_MOCK_LATENCY_RANGE_SECONDS))
    logger.info("mock chat received %d prior turn(s)", len(history))

    normalized = _strip_accents(question.lower())
    for scenario in _SCENARIOS:
        if any(keyword in normalized for keyword in scenario.keywords):
            logger.info("mock chat matched scenario: %s", scenario.keywords[0])
            return scenario.build()

    logger.info("mock chat fell through to generic response")
    return _generic_response()
