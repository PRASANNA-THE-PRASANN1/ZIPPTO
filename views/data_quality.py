"""Data Quality & Audit Trail."""
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import design, ui
from src.clean import CFG, ROOT

design.page_header(
    "Data Quality & Audit Trail",
    "Transparent raw-to-clean reconciliation, timezone normalisation, refund handling, and integrity checks.",
    pills=[
        ("Pipeline: src/clean.py → DuckDB", "brand"),
        ("Timezone: Asia/Kolkata (IST)", "neutral"),
    ],
)

path = ROOT / CFG["paths"]["outputs"] / "data_quality.json"
if not path.exists():
    st.error("Audit file `outputs/data_quality.json` not found. Run `python scripts/build.py` to generate it.")
    st.stop()

report = json.loads(path.read_text(encoding="utf-8"))
rec = report["reconciliation"]
issues = pd.DataFrame(report["issues"])
checks = pd.DataFrame(report["checks"].items(), columns=["Integrity check", "Rows failing"])

# Top KPI summary
k1 = st.columns(3)
k1[0].metric("Raw order rows", f"{rec['raw_rows']:,}", border=False)
k1[1].metric("Delivered (clean)", f"{rec['delivered_orders']:,}", border=False)
k1[2].metric(
    "Duplicates removed",
    f"{rec['less_exact_duplicate'] + rec['less_cross_system_duplicate']:,}",
    help=f"{rec['less_exact_duplicate']:,} exact + {rec['less_cross_system_duplicate']:,} cross-system (app + legacy_pos).",
    border=False,
)
k2 = st.columns(2)
k2[0].metric("UTC rows fixed", f"{int(issues.loc[issues.issue == 'UTC timestamps', 'raw_rows'].iat[0]):,}",
             help="Converted from UTC (+05:30) to IST before midnight classification.", border=False)
k2[1].metric("Reconciliation", "Balanced" if rec["balanced"] else "ERROR",
             help="raw − removed − moved == delivered_orders.", border=False)

# Reconciliation waterfall (exact additive counts!)
with st.container(border=True):
    st.markdown("### Cleaning Pipeline Reconciliation Waterfall")
    st.caption(
        "Sequential row accounting — note that raw issue counts below can overlap on the same row, "
        "whereas these step counts are mutually exclusive and reconcile exactly."
    )
    wf_x = [
        "Raw rows", "Exact dups", "Cross-system dups", "Test orders",
        "Cancelled", "Quarantined", "Refunds moved", "Delivered orders",
    ]
    wf_y = [
        rec["raw_rows"], -rec["less_exact_duplicate"], -rec["less_cross_system_duplicate"],
        -rec["less_test_order"], -rec["less_cancelled"], -rec["less_quarantined"],
        -rec["less_refund_rows_moved"], 0,
    ]
    wf_m = ["absolute", "relative", "relative", "relative", "relative", "relative", "relative", "total"]
    fig = go.Figure(
        go.Waterfall(
            x=wf_x,
            y=wf_y,
            measure=wf_m,
            increasing={"marker": {"color": design.PRIMARY}},
            decreasing={"marker": {"color": design.NEGATIVE}},
            totals={"marker": {"color": design.POSITIVE}},
            connector={"line": {"color": "#DCE3DE", "width": 1}},
            text=[f"{v:+,}" if m == "relative" else f"{rec['raw_rows'] if i == 0 else rec['delivered_orders']:,}"
                  for i, (v, m) in enumerate(zip(wf_y, wf_m))],
            textposition="outside",
        )
    )
    fig.update_yaxes(range=[0, rec["raw_rows"] * 1.15])
    design.style_fig(fig, yaxis_title="Rows", height=340, show_legend=False, hovermode="x")
    st.plotly_chart(fig, use_container_width=True)

# Issue register
with st.container(border=True):
    st.markdown("### Issue Register")
    st.caption("`raw_rows` counts overlapping occurrences before cleaning; `rows_at_step` counts rows affected at that pipeline step.")
    reg = issues.rename(columns={
        "issue": "Data quality issue",
        "raw_rows": "Raw affected",
        "rows_at_step": "At step",
        "rule": "Detection / cleaning rule",
        "removed": "Removed",
        "modified": "Modified",
        "remaining": "After",
        "status": "Status",
        "impact": "Analytical impact",
    })
    st.dataframe(
        reg[["Data quality issue", "Detection / cleaning rule", "Raw affected", "At step", "Removed", "Modified", "After", "Status", "Analytical impact"]],
        hide_index=True,
        use_container_width=True,
    )
    ui.download(reg, "data_quality_issue_register")

# Timezone & Refund explanations + Integrity checks
t_col, r_col = st.columns(2, gap="large")
with t_col:
    with st.container(border=True):
        st.markdown("### Timestamp Normalisation (UTC → IST)")
        st.markdown(
            """
- **Source mix:** `legacy_pos` logs UTC timestamps ending in `Z` (`102,224` raw rows); `app` logs IST.
- **Conversion:** UTC timestamps are shifted by `+05:30` to `Asia/Kolkata` (IST) **before** deduplication and hour classification.
- **Night window:** `00:00` inclusive to `04:00` exclusive IST (`hour ∈ {0, 1, 2, 3}`).
- **Launch cutoff:** `28 Sep 2026 00:00:00 IST` (Weeks 9–16).
- **Why this matters:** Leaving UTC rows unshifted flips **15,484 delivered orders** between Night and Day and shifts **171 delivered orders** across the `28 Sep 2026` launch cutoff (`17,710` / `201` across all `102,224` raw UTC rows).
            """
        )

with r_col:
    with st.container(border=True):
        st.markdown("### Refund Row Handling & Reproducibility")
        st.markdown(
            """
- **Refund structure:** Separate rows with `status = REFUNDED`, negative amounts, and IDs ending `-R` (`10,005` rows post-dedup).
- **Fix:** Moved into `fact_refunds` and linked back to the parent `order_id` with positive `refund_amount`.
- **Order count safety:** Refunds never add extra rows to delivered orders or inflate order counts.
- **Canonical city map:** 13 raw spelling variants (e.g., `Bangalore`, `BLR`, `Bombay`, `Gurgaon`, `Hyd`) mapped via `config.yaml`.
- **Reproducibility:** `src/clean.py` · `sql/model.sql` · `scripts/build.py` · `outputs/data_quality.json`.
            """
        )

with st.container(border=True):
    st.markdown("### Post-Cleaning Integrity Checks")
    checks["Status"] = checks["Rows failing"].map(lambda n: "PASS" if n == 0 else "FAIL")
    st.dataframe(checks, hide_index=True, use_container_width=True)
    st.caption(f"Verified date coverage: {report['date_range'][0]} to {report['date_range'][1]} IST.")
