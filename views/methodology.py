"""Methodology & AI Judgment."""
import json

import streamlit as st

from src import design, ui
from src.clean import CFG, ROOT

design.page_header(
    "Methodology & AI Judgment",
    "Complete metric definitions, statistical assumptions, limitations, and verified AI usage audit.",
    pills=[
        ("Single metric layer: src/metrics.py", "brand"),
        ("Verified against pandas + SQL", "pos"),
    ],
)

m1, m2 = st.columns(2, gap="medium")
with m1:
    with st.container(border=True):
        st.markdown("### Data Sources & Definitions")
        st.markdown(
            """
- **Dataset:** Zippto Night Owl v1.1 (3 Aug 2026 – 22 Nov 2026, 16 weeks, 4 cities: Bengaluru, Mumbai, Gurugram, Hyderabad).
- **Files:** `orders.csv`, `customers.csv`, `stores.csv`, `riders.csv`, `experiment_assignment.csv`, `cost_rider_by_hour.csv`, `cost_sheet.json`.
- **Night window:** `00:00` inclusive to `04:00` exclusive IST (`Asia/Kolkata`). Everything else is day.
- **Since launch:** `2026-09-28 00:00:00 IST` (Weeks 9–16).
- **Net GMV:** Gross GMV minus linked refunds (refund rows moved to `fact_refunds`).
- **On-time %:** `delivered_minutes <= promised_minutes`.
- **Refund rate:** Refunded GMV ÷ gross delivered GMV.
- **Repeat rate:** Customers with ≥2 delivered orders among customers with ≥1 delivered order in scope.
            """
        )

with m2:
    with st.container(border=True):
        st.markdown("### Cost Allocation & Statistical Methods")
        st.markdown(
            """
- **Net revenue:** `0.22 × (GMV − discount) + delivery_fee` (per `cost_sheet.json`).
- **Variable CM:** `net_revenue − rider_cost(IST hour) − ₹7 packaging`.
- **Fixed store cost:** `₹2,300` per night-enabled store-night since launch (incl. zero-order nights). Zero-order nights remain in `v_ledger` with `NULL` hour/group so subgroup filters never double-count fixed cost.
- **Refund policy:** Official CM excludes refunds per cost sheet; refund-adjusted sensitivity is reported separately.
- **Experiment:** Intention-to-treat (42,000 assigned users); SRM chi-square, Welch t-tests, 2-proportion z-test, 2,000-rep customer bootstrap, Holm-Bonferroni correction, per-customer slope test for novelty.
- **Forecast:** 3 rolling-origin folds, 14-day test horizon; simplest model within 5% of lowest WAPE selected (`holt_winters`).
            """
        )

with st.container(border=True):
    st.markdown("### Known Limitations & Assumptions")
    st.markdown(
        """
- Only 8 weeks of post-launch history exist — insufficient for a 28-day backtest, holiday effects, or annual seasonality.
- The randomised experiment tested the **free-delivery waiver**, not the existence of night delivery itself.
- Paid-fee store break-even scenarios apply control-group margin and do not model post-withdrawal habit loss.
- Forecast intervals assume independent daily errors and exclude pricing, policy, or store-count changes.
- Staff/lease exit commitments and customer acquisition costs are outside the dataset.
        """
    )

with st.container(border=True):
    st.markdown("### AI Judgment & Verification Log")
    eval_path = ROOT / CFG["paths"]["outputs"] / "ai_evaluation.json"
    if eval_path.exists():
        ev = json.loads(eval_path.read_text(encoding="utf-8"))
        e_cols = st.columns(3)
        e_cols[0].metric("Live eval model", ev["model"], border=False)
        e_cols[1].metric("Strict tool score", f"{ev['correct']} / {ev['scored']}", border=False)
        e_cols[2].metric("API errors", str(ev["api_errors"]), border=False)
    log_path = ROOT / "docs" / "AI_USAGE_LOG.md"
    if log_path.exists():
        st.markdown(log_path.read_text(encoding="utf-8"))
    else:
        st.info("`docs/AI_USAGE_LOG.md` not found.")
