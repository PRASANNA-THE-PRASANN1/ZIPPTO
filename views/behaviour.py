"""Customer Retention — Habits, Cohorts & Daytime Spillover."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import customers, design, ui


@st.cache_data
def _load(modified: float):
    con = ui.cursor()
    people = customers.behaviour_table(con)
    night_only_people = people[people.post_night_orders > 0].copy()
    city_rep = con.execute("""
        WITH pc AS (
          SELECT city, customer_id, count(*) AS n
          FROM fact_orders WHERE post_launch AND is_night GROUP BY 1, 2
        )
        SELECT city, count(*) AS night_customers,
          sum((n >= 2)::INT) AS repeat_customers,
          100.0 * avg((n >= 2)::INT) AS repeat_rate_pct,
          avg(n) AS avg_night_orders
        FROM pc GROUP BY 1 ORDER BY repeat_rate_pct DESC
    """).df()
    grp_rep = con.execute("""
        WITH pc AS (
          SELECT e.experiment_group, o.customer_id, count(*) AS n
          FROM fact_orders o JOIN dim_experiment e USING (customer_id)
          WHERE o.post_launch AND o.is_night GROUP BY 1, 2
        )
        SELECT experiment_group, count(*) AS night_customers,
          sum((n >= 2)::INT) AS repeat_customers,
          100.0 * avg((n >= 2)::INT) AS repeat_rate_pct,
          avg(n) AS avg_night_orders
        FROM pc GROUP BY 1 ORDER BY 1
    """).df()
    freq = (
        night_only_people.post_night_orders.clip(upper=10)
        .value_counts()
        .sort_index()
        .rename_axis("orders_bin")
        .reset_index(name="customers")
    )
    freq["label"] = freq.orders_bin.map(lambda v: "10+" if v == 10 else str(int(v)))
    return (
        customers.segments(people),
        customers.night_vs_other(people),
        customers.randomised_spillover(people),
        customers.cohorts(con),
        city_rep,
        grp_rep,
        freq,
        int(len(night_only_people)),
        int(night_only_people.night_repeat.sum()),
        float(night_only_people.post_night_orders.mean()),
        ui.query(filters={"post_launch": True, "is_night": True}).repeat_rate_pct.iat[0],
    )


design.page_header(
    "Customer Habits & Retention",
    "Examining repeat night ordering, cohort stickiness, segments, and daytime spillover.",
    pills=[
        ("Scope: Post-launch cohorts (28 Sep – 22 Nov 2026)", "brand"),
        ("Repeat definition: ≥2 night orders among night buyers", "neutral"),
    ],
)
design.scope_banner(
    "Retention cohorts and spillover tests use fixed post-launch customer populations so repeat-rate and "
    "causal denominators are never distorted by exploratory filters.",
    tone="info",
)

ui.cursor()
(
    segments, descriptive, randomised, cohorts,
    city_rep, grp_rep, freq, n_night, n_repeat, avg_freq, repeat_pct,
) = _load(ui.DB.stat().st_mtime)

k = st.columns(4)
k[0].metric("Night customers", f"{n_night:,}", help="Customers with ≥1 delivered night order since launch.", border=False)
k[1].metric("Repeat night customers", f"{n_repeat:,}", help="Customers with ≥2 delivered night orders since launch.", border=False)
k[2].metric("Night repeat rate", ui.pct(repeat_pct, 2), help="Repeat night customers ÷ all night customers since launch.", border=False)
k[3].metric("Avg night orders / buyer", f"{avg_freq:.2f}", help="Conditional on ≥1 night order since launch.", border=False)

# Frequency distribution + Segments
f_col, s_col = st.columns(2, gap="large")
with f_col:
    with st.container(border=True):
        st.markdown("### Night Order Frequency Distribution")
        st.caption(f"One-time buyers: {n_night - n_repeat:,} ({100 - repeat_pct:.1f}%) · Repeat buyers: {n_repeat:,} ({repeat_pct:.1f}%)")
        fig_freq = px.bar(
            freq,
            x="label",
            y="customers",
            color_discrete_sequence=[design.NIGHT],
            labels={"label": "Night orders since launch (10+ capped)", "customers": "Customers"},
        )
        design.style_fig(fig_freq, yaxis_title="Customers", height=295, show_legend=False)
        st.plotly_chart(fig_freq, use_container_width=True)

with s_col:
    with st.container(border=True):
        st.markdown("### Customer Segments (Since Launch)")
        seg_view = segments.copy()
        seg_view["segment"] = seg_view.segment.str.replace("_", " ").str.capitalize()
        fig_seg = px.bar(
            seg_view.sort_values("customers", ascending=False),
            x="segment",
            y="customers",
            color_discrete_sequence=[design.PRIMARY],
            labels={"segment": "", "customers": "Customers"},
        )
        design.style_fig(fig_seg, yaxis_title="Customers", height=295, show_legend=False)
        st.plotly_chart(fig_seg, use_container_width=True)

with st.container(border=True):
    st.markdown("### Segment Behaviour Summary")
    seg_tbl = segments.copy()
    seg_tbl["segment"] = seg_tbl.segment.str.replace("_", " ").str.capitalize()
    st.dataframe(seg_tbl.round(2), hide_index=True, use_container_width=True)
    ui.download(seg_tbl, "customer_segments")

# City & Experiment repeat rate comparisons
c_col, g_col = st.columns(2, gap="large")
with c_col:
    with st.container(border=True):
        st.markdown("### Night Repeat Rate by City")
        fig_cr = px.bar(
            city_rep.sort_values("repeat_rate_pct"),
            x="repeat_rate_pct",
            y="city",
            orientation="h",
            text=city_rep.sort_values("repeat_rate_pct").repeat_rate_pct.map(lambda v: f"{v:.1f}%"),
            color_discrete_sequence=[design.NIGHT],
            labels={"repeat_rate_pct": "Repeat rate (%)", "city": ""},
        )
        fig_cr.update_traces(textposition="outside")
        fig_cr.update_xaxes(range=[0, 100])
        design.style_fig(fig_cr, xaxis_title="Repeat rate (%)", height=250, show_legend=False, hovermode="y")
        st.plotly_chart(fig_cr, use_container_width=True)

with g_col:
    with st.container(border=True):
        st.markdown("### Night Repeat Rate by Experiment Group")
        st.caption("Conditional on purchasing at night (descriptive; not ITT).")
        grp_view = grp_rep.copy()
        grp_view["Group"] = grp_view.experiment_group.str.replace("_", " ").str.title()
        fig_gr = px.bar(
            grp_view,
            x="Group",
            y="repeat_rate_pct",
            color="Group",
            color_discrete_map={"Control": design.CONTROL, "Free Delivery": design.FREE_DELIVERY},
            text=grp_view.repeat_rate_pct.map(lambda v: f"{v:.1f}%"),
            labels={"repeat_rate_pct": "Repeat rate (%)", "Group": ""},
        )
        fig_gr.update_traces(textposition="outside")
        fig_gr.update_yaxes(range=[0, 100])
        design.style_fig(fig_gr, yaxis_title="Repeat rate (%)", height=250, show_legend=False)
        st.plotly_chart(fig_gr, use_container_width=True)

# Cohort retention heatmap + line view
with st.container(border=True):
    st.markdown("### First-Night Cohort Retention")
    st.caption("Only customers with a complete 14-day or 28-day follow-up window are included (no right-censoring bias).")
    tab_line, tab_hm = st.tabs(["Trend lines", "Cohort matrix"])
    cohorts_view = cohorts.copy()
    cohorts_view["window"] = cohorts_view.window_days.astype(str) + " days"
    cohorts_view["cohort_label"] = pd.to_datetime(cohorts_view.cohort_week).dt.strftime("%d %b")
    with tab_line:
        fig_coh = px.line(
            cohorts_view,
            x="cohort_week",
            y="repeat_pct",
            color="window",
            markers=True,
            color_discrete_map={"14 days": design.PRIMARY, "28 days": design.NIGHT},
            hover_data=["customers"],
            labels={"cohort_week": "First night-order week", "repeat_pct": "Ordered again (%)", "window": ""},
        )
        fig_coh.update_yaxes(range=[0, 100])
        design.style_fig(fig_coh, yaxis_title="Repeat %", height=290)
        st.plotly_chart(fig_coh, use_container_width=True)
    with tab_hm:
        piv = cohorts_view.pivot(index="window", columns="cohort_label", values="repeat_pct")
        fig_chm = go.Figure(
            go.Heatmap(
                z=piv.to_numpy(),
                x=list(piv.columns),
                y=list(piv.index),
                colorscale=[[0, "#E6F1EC"], [1, design.PRIMARY]],
                zmin=40,
                zmax=90,
                text=[[f"{v:.1f}%" if pd.notna(v) else "—" for v in r] for r in piv.to_numpy()],
                texttemplate="%{text}",
                hovertemplate="Window: %{y}<br>Cohort: %{x}<br>Repeat: %{z:.1f}%<extra></extra>",
            )
        )
        design.style_fig(fig_chm, height=200, show_legend=False, hovermode="closest")
        st.plotly_chart(fig_chm, use_container_width=True)
    st.caption("Later cohorts consist of customers who took longer to try night delivery, so cohort composition differs.")
    ui.download(cohorts.round(2), "night_cohorts")

# Daytime spillover analysis
with st.container(border=True):
    st.markdown("### Do Night Users Also Order More During the Day?")
    sp1, sp2 = st.columns(2, gap="medium")
    with sp1:
        st.markdown("**Descriptive comparison (association only)**")
        st.caption("Pre-to-post daytime change: night adopters minus others (excludes post-start signups). Selection bias applies.")
        st.dataframe(pd.DataFrame(descriptive).round(3), hide_index=True, use_container_width=True)
    with sp2:
        st.markdown("**Randomised experiment effect (causal for offer)**")
        st.caption("Effect of the free night-delivery offer on daytime purchasing across all 42,000 assigned customers.")
        st.dataframe(pd.DataFrame(randomised)[["metric", "treatment", "control", "diff", "ci_low", "ci_high", "p"]].round(3),
                     hide_index=True, use_container_width=True)
    day = randomised[0]
    clear = day["ci_low"] > 0 or day["ci_high"] < 0
    st.caption(
        f"Causal estimate for daytime orders/user: **{day['diff']:+.3f}** (95% CI [{day['ci_low']:.3f}, {day['ci_high']:.3f}], "
        f"p = {design.fmt_p(day['p'])}) — **{'statistically measurable effect' if clear else 'no statistically significant spillover'}**. "
        "Note: observational comparisons cannot prove causality because heavier buyers self-select into night ordering."
    )
