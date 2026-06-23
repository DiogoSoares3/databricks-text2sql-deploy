"""Oráculo — Streamlit chat UI for the text-to-SQL agent, served as a Databricks App.

Thin by design: the harness (tracing, evals, registry, serving, CI) is upstream.
This calls the Model Serving endpoint, renders the answer + SQL + chart, groups a
conversation into one trace session, and logs 👍/👎 as MLflow feedback — the human
signal `build_dataset.py` later curates into regression sets.

Auth comes from the App's service principal (the App is granted CAN_QUERY on the
endpoint via resources/app.yml), so ``WorkspaceClient()`` needs no token here.
"""

from __future__ import annotations

import base64
import os
import uuid

import mlflow
import streamlit as st
from databricks.sdk import WorkspaceClient

ENDPOINT = os.getenv("SERVING_ENDPOINT", "text2sql-agent-dev")
_NO_TRACE = "MLFLOW_NO_OP_SPAN_TRACE_ID"  # Free-Edition serving has no trace capture

st.set_page_config(page_title="Oráculo", page_icon="🔮")
st.title("🔮 Oráculo")
st.caption(f"Pergunte sobre os dados de educação do Espírito Santo · `{ENDPOINT}`")


@st.cache_resource
def _client() -> WorkspaceClient:
    return WorkspaceClient()


def _ask(messages: list[dict]) -> tuple[str, dict]:
    """POST to /invocations (not serving_endpoints.query, which drops custom_outputs)."""
    payload = {
        "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
        "context": {"conversation_id": st.session_state.session_id},
    }
    path = f"/serving-endpoints/{ENDPOINT}/invocations"
    resp = _client().api_client.do("POST", path, body=payload)
    answer = (resp.get("messages") or [{}])[-1].get("content", "")
    return answer, resp.get("custom_outputs") or {}


def _render_chart(chart: str | None) -> None:
    """Render the agent's chart, a ``data:image/png;base64,...`` data URL."""
    if not chart:
        return
    data = chart.split(",", 1)[1] if chart.startswith("data:") else chart
    st.image(base64.b64decode(data))


def _log_feedback(trace_id: str | None, positive: bool) -> None:
    if not trace_id or trace_id == _NO_TRACE:
        st.toast("Feedback indisponível neste ambiente (sem trace).")
        return
    try:
        mlflow.set_tracking_uri("databricks")
        mlflow.log_feedback(trace_id=trace_id, name="user_thumbs", value=1.0 if positive else 0.0)
        st.toast("Obrigado pelo feedback!")
    except Exception as exc:  # best-effort
        st.toast(f"Não foi possível registrar o feedback: {exc}")


if "session_id" not in st.session_state:
    st.session_state.session_id = uuid.uuid4().hex
if "messages" not in st.session_state:
    st.session_state.messages = []


def _render(msg: dict, idx: int) -> None:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sql"):
            st.code(msg["sql"], language="sql")
        _render_chart(msg.get("chart"))
        if msg["role"] == "assistant":
            choice = st.feedback("thumbs", key=f"fb_{idx}")
            if choice is not None:
                _log_feedback(msg.get("trace_id"), positive=choice == 1)


for i, m in enumerate(st.session_state.messages):
    _render(m, i)

if prompt := st.chat_input("Faça uma pergunta..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    _render(st.session_state.messages[-1], len(st.session_state.messages) - 1)
    with st.chat_message("assistant"), st.spinner("Consultando o gold..."):
        answer, co = _ask(st.session_state.messages)
        st.markdown(answer)
        if co.get("sql"):
            st.code(co["sql"], language="sql")
        _render_chart(co.get("chart"))
    st.session_state.messages.append({
        "role": "assistant", "content": answer,
        "sql": co.get("sql"), "chart": co.get("chart"), "trace_id": co.get("trace_id"),
    })
    st.rerun()
