"""Ask Zippto — Grounded Conversational Analytics."""
import os

import plotly.express as px
import streamlit as st
from dotenv import load_dotenv

from src import ai, design, ui
from src.clean import ROOT

LIMIT = 30
SUGGESTIONS = [
    "What is driving negative night margins?",
    "Did free delivery work in the experiment?",
    "Compare day and night on-time rate",
    "Which city has the most negative night margin per order?",
    "Forecast night demand for the next 4 weeks",
    "Refund rate by city at night",
]


def _secret(name: str) -> str:
    try:
        return os.getenv(name) or st.secrets.get(name, "")
    except FileNotFoundError:
        return ""


load_dotenv(ROOT / ".env")
key, model = _secret("GEMINI_API_KEY"), _secret("GEMINI_MODEL")

design.page_header(
    "Ask Zippto",
    "Explore business performance using natural language — every number is queried directly from DuckDB.",
    pills=[
        ("Read-only DuckDB guardrails", "pos"),
        ("No customer-level PII exposed", "neutral"),
    ],
)

llm = None
if key and model and st.session_state.get("calls", 0) < LIMIT:
    llm = ai.Gemini(key, model)
    st.success(f"Gemini mode active ({model}) — {LIMIT - st.session_state.get('calls', 0)} calls remaining this session.")
else:
    reason = "the session limit is reached" if st.session_state.get("calls", 0) >= LIMIT else "no API key is set"
    st.warning(f"Fallback mode (deterministic keyword rules, no external LLM) because {reason}.")

st.markdown('<div class="zi-divider-label">Suggested Questions</div>', unsafe_allow_html=True)
clicked = None
for row_idx, row_items in enumerate((SUGGESTIONS[:3], SUGGESTIONS[3:])):
    for col_idx, (col, text) in enumerate(zip(st.columns(3), row_items)):
        if col.button(text, use_container_width=True, key=f"sug_{row_idx * 3 + col_idx}"):
            clicked = text

question = st.chat_input("Ask about orders, GMV, margin, on-time %, refunds, the experiment or forecast", max_chars=500) or clicked

def _build_context(history: list) -> str:
    """Compact sanitized aggregate context from last 3 turns (no PII, no SQL)."""
    snippets = []
    for asked, _, req, res in history[-3:]:
        if res.refused or req is None:
            continue
        ans = (res.wording or res.answer)[:260]
        snippets.append(f"User: {asked}\nAssistant ({req.tool}, filters={res.filters}): {ans}")
    return "\n".join(snippets)[:1200]


con = ui.cursor()
if question:
    with st.spinner("Querying verified warehouse metrics..."):
        st.session_state["calls"] = st.session_state.get("calls", 0) + (llm is not None)
        ctx = _build_context(st.session_state.get("history", []))
        st.session_state.setdefault("history", []).append((question, *ai.ask(con, question, llm, context=ctx)))

if st.session_state.get("history"):
    if st.button("Clear conversation", key="ask_clear_btn"):
        st.session_state["history"] = []
        st.rerun()

history = st.session_state.get("history", [])[-6:]
if not history:
    design.scope_banner(
        "Ask a question above or select a suggestion. Every response shows its verified answer, data table, "
        "SQL query, definition, filters, and analytical caveats. Unsafe SQL or PII requests are blocked.",
        tone="info",
    )

for index, (asked, mode, request, result) in enumerate(reversed(history)):
    st.chat_message("user").write(asked)
    with st.chat_message("assistant"):
        st.write((result.wording or result.answer).replace("$", "\\$"))
        is_security_block = result.refused and request is None
        is_out_of_scope = result.refused and request is not None
        if is_security_block:
            pill_html = design.pill("Blocked · safety guardrail", "neg")
        elif is_out_of_scope:
            pill_html = design.pill("Not available in dataset", "warn")
        elif mode == "gemini":
            pill_html = design.pill("Gemini mode · verified", "brand")
        else:
            pill_html = design.pill("Fallback mode · verified", "warn")
        st.markdown(pill_html, unsafe_allow_html=True)
        if result.refused:
            continue
        if result.wording:
            st.caption(f"**Verified database result:** {result.answer}")
        st.caption(f"**Definition:** {result.definition}. **Filters:** {result.filters or 'none'}.")
        if result.limitation:
            st.caption(f"**Caveat:** {result.limitation}")

        table = result.table
        if not table.empty:
            st.dataframe(table, hide_index=True, use_container_width=True)
            groups = request.group_by or (["week_start"] if request.tool == "get_trend" else [])
            if len(groups) == 1 and groups[0] in table.columns:
                draw = px.line if groups[0] in ("week_start", "order_date", "hour") else px.bar
                fig = draw(table, x=groups[0], y=table.columns[-1], color_discrete_sequence=[design.PRIMARY])
                design.style_fig(fig, height=270, show_legend=False)
                st.plotly_chart(fig, use_container_width=True, key=f"ask_chart_{index}")

        if result.sql:
            with st.expander("View SQL"):
                st.code(result.sql, language="sql")
                if result.params:
                    st.write("Parameters:", result.params)
        with st.expander("View methodology & guardrails"):
            st.write(
                f"Tool selected: `{request.tool}` · Read-only DuckDB connection · "
                "Output restricted to approved aggregates (max 50 rows) · "
                "Number-grounding check discards any LLM rewrite containing unverified numbers."
            )
