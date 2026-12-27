"""Business Questions — Verified SQL Answers (Q1–Q12)."""
import pandas as pd
import streamlit as st

from src import answers, design, ui
from src.clean import ROOT

INTERPRETATIONS = {
    1: "Baseline cleaned volume across all 16 weeks (8 pre-launch, 8 post-launch), reconciling exactly with the audit waterfall.",
    2: "Bengaluru and Mumbai together drive over 64% of post-launch Net GMV.",
    3: "Nearly one in six post-launch orders occurs between midnight and 4 AM IST.",
    4: "Night baskets are ~₹100 smaller than daytime baskets, compressing variable margin headroom.",
    5: "Night deliveries hit the SLA far more often than daytime orders due to lighter traffic and lower congestion.",
    6: "Day orders earn healthy positive margin; night orders turn negative once INR 2,300/store-night fixed cost is included.",
    7: "Hyderabad suffers the steepest per-order night loss driven by low order density per store-night.",
    8: "Most customers who try night delivery order again, though free delivery contributed to early trial.",
    9: "Refunded GMV share is ~0.9 pp higher at night than during the day.",
    10: "Includes both exact row duplicates and cross-system (app + legacy_pos) double logging.",
    11: "All legacy_pos rows arrived stamped in UTC (`Z`) and were converted to IST before classification.",
    12: "Free delivery raised night orders per assigned user by 14.85% on an intention-to-treat basis.",
}

design.page_header(
    "Business Questions — Verified Answers",
    "Official answers to all 12 challenge questions, backed by the exact DuckDB SQL executed against the warehouse.",
    pills=[
        ("Scope: Fixed official definitions", "brand"),
        ("Global filters do not apply", "neutral"),
    ],
)

con = ui.cursor()
records = []
for i, (question, unit, definition) in enumerate(answers.QUESTIONS, 1):
    sql_path = f"sql/questions/q{i:02d}.sql"
    sql = (ROOT / sql_path).read_text(encoding="utf-8").strip()
    df = answers.run(con, i)
    summary = "; ".join(", ".join(f"{c}={v}" for c, v in r.items()) for r in df.to_dict("records"))
    records.append({
        "id": i,
        "question": question,
        "answer": summary,
        "unit": unit,
        "definition": definition,
        "sql_file": sql_path,
        "sql": sql,
        "frame": df,
    })

export_df = pd.DataFrame([{k: r[k] for k in ("id", "question", "answer", "unit", "definition", "sql_file", "sql")} for r in records])

top_l, top_r = st.columns([3, 1], vertical_alignment="center")
term = top_l.text_input("Search questions, SQL, or metrics", placeholder="e.g. refund, margin, UTC, repeat...", key="bq_search")
with top_r:
    st.markdown("<div style='height:1.45rem'></div>", unsafe_allow_html=True)
    ui.download(export_df, "zippto_12_answers", label="Export answer table CSV")

shown = [
    r for r in records
    if not term.strip() or term.lower() in f"q{r['id']} {r['question']} {r['answer']} {r['definition']} {r['sql']}".lower()
]
if not shown:
    st.info("No questions match your search filter.")
    st.stop()

st.caption(f"Showing {len(shown)} of 12 verified questions. Source: `data/zippto.duckdb` (`sql/model.sql`).")
for r in shown:
    with st.container(border=True):
        h_l, h_r = st.columns([4, 1.3], vertical_alignment="center")
        h_l.markdown(f"**Q{r['id']}. {r['question']}**")
        h_r.markdown(
            f"<div style='text-align:right'>{design.pill(r['unit'], 'brand')}</div>",
            unsafe_allow_html=True,
        )
        st.dataframe(r["frame"], hide_index=True, use_container_width=True)
        st.caption(
            f"**Interpretation:** {INTERPRETATIONS[r['id']]}  \n"
            f"**Definition:** {r['definition']} · **Source:** `{r['sql_file']}`"
        )
        with st.expander("View exact SQL (copyable)"):
            st.code(r["sql"], language="sql")
