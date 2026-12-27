"""Experiment Analysis — Free Delivery A/B Readout."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import design, experiment, ui

LABELS = {
    "night_orders_per_user": "Night orders per user (ITT)",
    "night_conversion": "Night conversion rate (ITT)",
    "night_aov": "Night AOV (conditional on order)",
    "night_cm_per_order": "Night var. CM / order (conditional)",
    "night_cm_per_user": "Night var. CM per user (ITT)",
    "total_cm_per_user": "Total var. CM per user (ITT)",
}


@st.cache_data
def _results(modified: float):
    return experiment.run(ui.cursor())


design.page_header(
    "Free Delivery Experiment",
    "Measuring whether the delivery-fee waiver creates incremental demand and economically valuable behaviour.",
    pills=[
        ("Scope: Intention-to-treat (42,000 assigned users)", "brand"),
        ("Period: Post-launch (Weeks 9–16)", "neutral"),
    ],
)
design.scope_banner(
    "Global dashboard filters are intentionally disabled here so randomization balance and intention-to-treat "
    "denominators always retain every eligible assigned customer, including zero-order users.",
    tone="info",
)

ui.cursor()
report, weekly = _results(ui.DB.stat().st_mtime)
check = report["randomisation"]
table = pd.DataFrame(report["outcomes"]).set_index("metric")

# Experiment design summary
with st.container(border=True):
    st.markdown("### Experiment Design Summary")
    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Treatment (free delivery)", f"{check['treatment_n']:,}", help="Night delivery fee waived.", border=False)
    d2.metric("Control (standard fee)", f"{check['control_n']:,}", help="Standard ₹25 night delivery fee.", border=False)
    d3.metric("SRM chi-square p-value", f"{check['srm_p']:.2f}", help="p > 0.05 supports expected 50/50 split.", border=False)
    d4.metric("Max baseline |SMD|", f"{check['max_abs_smd']:.3f}", help="|SMD| < 0.10 indicates good covariate balance.", border=False)
    st.caption(
        "Unit of randomisation: customer_id · Assignment duplicates: "
        f"{check['duplicate_assignments']} · Analysis period: 28 Sep – 22 Nov 2026 (8 weeks) · "
        "Methodology: intention-to-treat (ITT) across all assigned customers; margins are variable (before fixed store cost)."
    )

# Primary outcome spotlight
prim = table.loc["night_orders_per_user"]
p_cols = st.columns(2)
p_cols[0].metric("Primary: Free Delivery", f"{prim.treatment:.4f}", help="Night orders per assigned treatment user.", border=False)
p_cols[1].metric("Primary: Control", f"{prim.control:.4f}", help="Night orders per assigned control user.", border=False)
p_cols2 = st.columns(2)
p_cols2[0].metric(
    "Absolute Effect",
    f"{prim['diff']:+.4f} ord/user",
    delta=f"95% CI [{prim.ci_low:+.3f}, {prim.ci_high:+.3f}]",
    delta_color="normal",
    border=False,
)
p_cols2[1].metric(
    "Relative Lift",
    f"+{prim.lift_pct:.1f}%" if prim.lift_pct >= 0 else f"{prim.lift_pct:.1f}%",
    delta=f"p = {design.fmt_p(prim.p)}",
    delta_color="normal",
    border=False,
)

# Randomization balance + Exposure verification
b_col, e_col = st.columns([1.25, 1.0], gap="large")
with b_col:
    with st.container(border=True):
        st.markdown("### Baseline Covariate Balance")
        bal = pd.DataFrame(check["balance"]).round(3)
        st.dataframe(bal, hide_index=True, use_container_width=True)
        st.caption("All pre-launch and city covariates sit well below the |SMD| = 0.10 balance threshold.")

with e_col:
    with st.container(border=True):
        st.markdown("### Manipulation Check: Actual Fees Charged")
        exp_df = pd.DataFrame(report["exposure"]).copy()
        exp_df["Window"] = exp_df.is_night.map({True: "Night (00–04)", False: "Day (04–24)"})
        exp_df["Group"] = exp_df.experiment_group.str.replace("_", " ").str.title()
        st.dataframe(
            exp_df[["Group", "Window", "orders", "mean_fee", "free_pct"]].round(2),
            hide_index=True,
            use_container_width=True,
            column_config={
                "orders": st.column_config.NumberColumn("Orders", format="%d"),
                "mean_fee": st.column_config.NumberColumn("Avg fee (₹)", format="₹%.2f"),
                "free_pct": st.column_config.NumberColumn("Free %", format="%.1f%%"),
            },
        )
        st.caption("Confirms the fee waiver applied cleanly to night orders in the treatment arm.")

# Secondary outcomes table + Forest plot
with st.container(border=True):
    st.markdown("### Primary & Secondary Outcomes")
    st.caption(
        "Welch tests for per-user means, two-proportion z-test for conversion, and 2,000-rep customer bootstrap for "
        "order-weighted ratios (AOV, CM/order). Holm-Bonferroni correction adjusts secondary outcome p-values."
    )
    view = table.assign(metric=table.index.map(LABELS))[
        ["metric", "role", "treatment", "control", "diff", "ci_low", "ci_high", "lift_pct", "p", "p_holm"]
    ]
    shown = view.round(4).assign(
        p=view.p.map(design.fmt_p),
        p_holm=view.p_holm.map(design.fmt_p),
    )
    st.dataframe(shown, hide_index=True, use_container_width=True)
    ui.download(view, "experiment_effects")

    unit_mode = st.radio(
        "Forest plot scale",
        ["Relative difference (% of control)", "Per-user absolute difference (INR)"],
        horizontal=True,
        key="exp_forest_scale",
    )
    if unit_mode.startswith("Relative"):
        rel = table[["diff", "ci_low", "ci_high"]].div(table.control.abs(), axis=0) * 100
        y_vals = [LABELS[k] for k in rel.index]
        x_vals = rel["diff"]
        arr_plus = rel.ci_high - rel["diff"]
        arr_minus = rel["diff"] - rel.ci_low
        x_label = "Effect as % of control mean (95% CI)"
    else:
        sub = table.loc[["night_cm_per_user", "total_cm_per_user"]]
        y_vals = [LABELS[k] for k in sub.index]
        x_vals = sub["diff"]
        arr_plus = sub.ci_high - sub["diff"]
        arr_minus = sub["diff"] - sub.ci_low
        x_label = "Absolute difference per assigned user (INR, 95% CI)"

    fig_f = go.Figure(
        go.Scatter(
            x=x_vals,
            y=y_vals,
            mode="markers",
            marker=dict(color=design.FREE_DELIVERY, size=10),
            error_x=dict(type="data", symmetric=False, array=arr_plus, arrayminus=arr_minus, color=design.NIGHT, thickness=1.8),
            hovertemplate="<b>%{y}</b><br>Effect: %{x:.2f}<extra></extra>",
        )
    )
    fig_f.add_vline(x=0, line_dash="dash", line_color=design.MUTED)
    fig_f.update_yaxes(autorange="reversed")
    design.style_fig(fig_f, xaxis_title=x_label, height=290 if unit_mode.startswith("Relative") else 210, show_legend=False, hovermode="y")
    st.plotly_chart(fig_f, use_container_width=True)

# Novelty effect over weeks
with st.container(border=True):
    st.markdown("### Novelty Effect Check: Weekly Lift Over Time")
    fig_n = go.Figure(
        go.Scatter(
            x=weekly.week,
            y=weekly.lift_pct,
            mode="lines+markers",
            line=dict(color=design.FREE_DELIVERY, width=2.5),
            marker=dict(size=7),
            error_y=dict(
                type="data",
                symmetric=False,
                array=weekly.lift_ci_high - weekly.lift_pct,
                arrayminus=weekly.lift_pct - weekly.lift_ci_low,
                color="rgba(11, 107, 77, 0.50)",
                thickness=1.6,
            ),
            hovertemplate="Week %{x}<br>Lift: %{y:.1f}%<extra></extra>",
        )
    )
    fig_n.add_hline(y=0, line_dash="dash", line_color=design.MUTED)
    design.style_fig(fig_n, xaxis_title="Week since launch", yaxis_title="Lift in night orders / user (%)", height=310, show_legend=False)
    st.plotly_chart(fig_n, use_container_width=True)
    trend = report["novelty"]
    st.caption(
        f"Lift decayed from **{weekly.lift_pct.iat[0]:.1f}%** in Week {weekly.week.iat[0]} to "
        f"**{round(weekly.lift_pct.iat[-1], 1) + 0:.1f}%** in Week {weekly.week.iat[-1]}. "
        f"Per-customer weekly slope difference test (accounts for repeated measures): **p = {trend['p']:.2g}** "
        f"(slope diff {trend['lift_change_per_week']:+.4f} orders/user/week, 95% CI [{trend['ci_low']:+.4f}, {trend['ci_high']:+.4f}])."
    )

# Business interpretation
night_cm = table.loc["night_cm_per_user"]
tot_cm = table.loc["total_cm_per_user"]
design.decision_card(
    "Statistically significant demand lift, but financially value-destroying.",
    [
        (
            "Incremental demand",
            f"Free delivery lifted night orders/user by {prim.lift_pct:+.1f}% ({prim['diff']:+.3f}/user, p = {design.fmt_p(prim.p)}), "
            "yet conversion showed no significant gain (p = " + design.fmt_p(table.loc["night_conversion", "p"]) + ").",
        ),
        (
            "Financial sustainability",
            f"Night variable margin/user fell by {design.fmt_inr_exact(abs(night_cm['diff']), 2)} "
            f"(total ~{ui.inr(abs(report['commercial']['incremental_night_cm_inr']))} across treated users since launch).",
        ),
        (
            "Total margin & decay",
            f"Total CM/user shifted by {design.fmt_inr_exact(tot_cm['diff'], 2)} (raw p = {design.fmt_p(tot_cm.p)}, "
            f"Holm p = {design.fmt_p(tot_cm.p_holm)}), and the weekly order lift faded to near zero by Week 8.",
        ),
    ],
    "This readout evaluates the free-delivery fee waiver only — not the existence of night delivery itself.",
)
