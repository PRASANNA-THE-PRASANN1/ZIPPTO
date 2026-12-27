"""Executive Overview — Night Owl Analytics."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import design, ui

filters = ui.sidebar_filters()
period = ui.period_label()
total = ui.query(filters=filters).iloc[0]

def _export_top():
    ui.download(
        pd.DataFrame([total]).round(2),
        "executive_overview_summary",
        label="Export summary CSV",
    )

design.page_header(
    "Night Owl — Executive Overview",
    "Evaluating the economics, growth impact and operational performance of midnight delivery.",
    pills=design.filter_pills(filters, period),
    right_slot=_export_top,
)

if not total.orders and not (total.fixed_cost > 0):
    st.info("No data matches the active filter selection. Reset or broaden a filter in the sidebar.")
    st.stop()

# Comparison baseline: pre-launch (same city/group/hour filters) when viewing Since launch
pre_filters = None
if filters.get("post_launch") is True:
    cand = {k: v for k, v in filters.items() if k not in ("post_launch", "week_start")}
    cand["post_launch"] = False
    pre_row = ui.query(filters=cand).iloc[0]
    if pre_row.orders > 0:
        pre_filters = pre_row

def _rel_delta(cur: float, prev: float | None, label: str = "vs pre-launch") -> str | None:
    if prev is None or pd.isna(cur) or pd.isna(prev) or prev == 0:
        return None
    change = 100.0 * (cur - prev) / abs(prev)
    sign = "+" if change > 0 else "−" if change < 0 else ""
    return f"{sign}{abs(change):.1f}% {label}"

def _pp_delta(cur: float, prev: float | None, label: str = "vs pre-launch") -> str | None:
    if prev is None or pd.isna(cur) or pd.isna(prev):
        return None
    return f"{design.fmt_signed_pp(cur - prev)} {label}"

def _inr_delta(cur: float, prev: float | None, label: str = "vs pre-launch") -> str | None:
    if prev is None or pd.isna(cur) or pd.isna(prev):
        return None
    diff = cur - prev
    sign = "+" if diff > 0 else "−" if diff < 0 else ""
    return f"{sign}₹{abs(diff):,.2f} {label}"

# 6 mandatory KPI cards (preserving exact labels "Margin per order" and "Repeat rate")
r1 = st.columns(3)
r1[0].metric(
    "Delivered Orders",
    "n/a" if pd.isna(total.orders) else f"{int(total.orders):,}",
    delta=_rel_delta(total.orders, pre_filters.orders if pre_filters is not None else None),
    help="Cleaned, deduplicated, non-test delivered orders in the selected scope.",
    border=False,
)
r1[1].metric(
    "Net GMV",
    ui.inr(total.net_gmv),
    delta=_rel_delta(total.net_gmv, pre_filters.net_gmv if pre_filters is not None else None),
    help="Gross GMV minus refunded GMV (refunds linked to parent order). Exact: "
         + design.fmt_inr_exact(total.net_gmv),
    border=False,
)
r1[2].metric(
    "Average Order Value",
    ui.inr(total.aov, 2),
    delta=_inr_delta(total.aov, pre_filters.aov if pre_filters is not None else None),
    help="Gross GMV divided by delivered orders (pre-discount).",
    border=False,
)

r2 = st.columns(3)
r2[0].metric(
    "Margin per order",
    ui.inr(total.cm_per_order, 2),
    delta=_inr_delta(total.cm_per_order, pre_filters.cm_per_order if pre_filters is not None else None),
    help="22% of (GMV − discount) + delivery fee − rider − ₹7 packaging − allocated night store cost "
         "(INR 2,300 per enabled store-night). Refunds are excluded per cost sheet.",
    border=False,
)
r2[1].metric(
    "Repeat rate",
    ui.pct(total.repeat_rate_pct),
    delta=_pp_delta(total.repeat_rate_pct, pre_filters.repeat_rate_pct if pre_filters is not None else None),
    help="Share of ordering customers in the active selection who placed 2 or more orders.",
    border=False,
)
r2[2].metric(
    "On-Time Delivery Rate",
    ui.pct(total.on_time_pct),
    delta=_pp_delta(total.on_time_pct, pre_filters.on_time_pct if pre_filters is not None else None),
    help="Percentage of delivered orders arriving at or before promised_minutes.",
    border=False,
)

if pre_filters is not None:
    st.markdown(
        '<div class="zi-kpi-foot">Comparison deltas measure the 8 post-launch weeks against the 8 pre-launch weeks '
        '(matching city, hour band, and experiment group). Relative changes use %; rates use percentage points (pp).</div>',
        unsafe_allow_html=True,
    )
elif filters.get("post_launch") is True and "night" in filters.get("hour_band", []):
    design.scope_banner(
        "No pre-launch baseline exists for night hours (00:00–04:00 IST launched 28 Sep 2026), so comparison deltas are omitted.",
        tone="info",
    )

if "experiment_group" in filters or "hour_band" in filters:
    ledger_scope = {k: v for k, v in filters.items() if k in ("city", "week_start", "post_launch")}
    full_fixed = float(ui.query(filters=ledger_scope).fixed_cost.iat[0])
    shown_fixed = float(total.fixed_cost or 0.0)
    unalloc = max(0.0, full_fixed - shown_fixed)
    design.scope_banner(
        f"Subgroup allocation view: {ui.inr(shown_fixed)} of {ui.inr(full_fixed)} total night-store fixed cost "
        f"is allocated to orders in this selection ({ui.inr(unalloc)} sits in other hours/groups). "
        "Zero-order store-nights carry no hour or experiment group.",
        tone="warn",
    )

# Weekly performance + City profitability
base = {k: v for k, v in filters.items() if k != "hour_band"}
left, right = st.columns([1.3, 1.0], gap="large")

with left:
    with st.container(border=True):
        st.markdown("### Weekly Performance")
        metric_choice = st.radio(
            "Metric",
            ["Delivered orders", "Net GMV (INR)"],
            horizontal=True,
            label_visibility="collapsed",
            key="overview_weekly_metric",
        )
        weekly = ui.query(("week_start", "is_night"), base)
        weekly["period"] = weekly.is_night.map({True: "Night (00–04)", False: "Day (04–24)"})
        field = "orders" if metric_choice == "Delivered orders" else "net_gmv"
        fig_w = px.line(
            weekly,
            x="week_start",
            y=field,
            color="period",
            markers=True,
            color_discrete_map={"Day (04–24)": design.DAY, "Night (00–04)": design.NIGHT},
            labels={"week_start": "", field: metric_choice, "period": ""},
        )
        fig_w.update_traces(line=dict(width=2.4), marker=dict(size=6))
        design.style_fig(fig_w, yaxis_title=metric_choice, height=315)
        st.plotly_chart(fig_w, use_container_width=True)

with right:
    with st.container(border=True):
        st.markdown("### Contribution Margin / Order by City")
        view_mode = st.radio(
            "View",
            ["Night", "Day", "Active selection"],
            horizontal=True,
            label_visibility="collapsed",
            key="overview_city_mode",
        )
        city_scope = filters if view_mode == "Active selection" else {**base, "is_night": view_mode == "Night"}
        cities = ui.query(("city",), city_scope).dropna(subset=["cm_per_order"]).sort_values("cm_per_order")
        if cities.empty:
            st.info("No orders in this city view.")
        else:
            colors = [design.POSITIVE if v >= 0 else design.NEGATIVE for v in cities.cm_per_order]
            fig_c = go.Figure(
                go.Bar(
                    x=cities.cm_per_order,
                    y=cities.city,
                    orientation="h",
                    marker=dict(color=colors, line=dict(width=0)),
                    text=[design.fmt_inr_exact(v, 2) for v in cities.cm_per_order],
                    textposition="outside",
                    cliponaxis=False,
                    customdata=cities[["orders", "full_cm"]].to_numpy(),
                    hovertemplate=(
                        "<b>%{y}</b><br>"
                        "CM/order: ₹%{x:,.2f}<br>"
                        "Orders: %{customdata[0]:,.0f}<br>"
                        "Total CM: ₹%{customdata[1]:,.0f}<extra></extra>"
                    ),
                )
            )
            fig_c.add_vline(x=0, line_width=1.3, line_color=design.TEXT)
            pad = max(abs(cities.cm_per_order).max() * 0.34, 8)
            fig_c.update_xaxes(range=[min(0, cities.cm_per_order.min()) - pad, max(0, cities.cm_per_order.max()) + pad])
            design.style_fig(fig_c, xaxis_title="INR per delivered order", height=315, show_legend=False, hovermode="y")
            st.plotly_chart(fig_c, use_container_width=True)

# Day vs Night snapshot + Experiment impact summary
ev = ui.executive_evidence(ui.DB.stat().st_mtime)
outcomes = ev["outcomes"]
prim = outcomes.loc["night_orders_per_user"]
cm_user = outcomes.loc["night_cm_per_user"]

snap_l, snap_r = st.columns([1.25, 1.0], gap="large")
with snap_l:
    with st.container(border=True):
        st.markdown("### Night vs Day Snapshot")
        compare = ui.query(("is_night",), base)
        if compare.empty:
            st.info("No records available for comparison.")
        else:
            compare.insert(0, "Period", compare.pop("is_night").map({True: "Night (00–04)", False: "Day (04–24)"}))
            tbl = compare[["Period", "orders", "aov", "variable_cm_per_order", "cm_per_order", "on_time_pct", "refund_rate_pct"]].round(2)
            st.dataframe(
                tbl,
                hide_index=True,
                use_container_width=True,
                column_config={
                    "orders": st.column_config.NumberColumn("Orders", format="%d"),
                    "aov": st.column_config.NumberColumn("AOV (₹)", format="₹%.2f"),
                    "variable_cm_per_order": st.column_config.NumberColumn("Var. CM (₹)", format="₹%.2f"),
                    "cm_per_order": st.column_config.NumberColumn("CM/order (₹)", format="₹%.2f"),
                    "on_time_pct": st.column_config.NumberColumn("On-time %", format="%.1f%%"),
                    "refund_rate_pct": st.column_config.NumberColumn("Refund %", format="%.2f%%"),
                },
            )
            night_city = ui.query(("city",), {**base, "is_night": True}).dropna(subset=["cm_per_order"]).sort_values("cm_per_order")
            if not night_city.empty:
                losing = int((night_city.cm_per_order < 0).sum())
                st.caption(
                    f"{losing} of {len(night_city)} cities lose money on night orders after store cost. "
                    f"Weakest: {night_city.iloc[0].city} ({ui.inr(night_city.iloc[0].cm_per_order, 2)}/order). "
                    f"Strongest: {night_city.iloc[-1].city} ({ui.inr(night_city.iloc[-1].cm_per_order, 2)}/order)."
                )

with snap_r:
    with st.container(border=True):
        st.markdown("### Free-Delivery Experiment Impact")
        st.caption("Fixed ITT scope: all 42,000 assigned users since launch (global filters do not alter ITT denominators).")
        e_cols = st.columns(3)
        e_cols[0].metric("Free delivery", f"{prim.treatment:.4f}", help="Night orders per assigned user (treatment).", border=False)
        e_cols[1].metric("Control", f"{prim.control:.4f}", help="Night orders per assigned user (control).", border=False)
        e_cols[2].metric(
            "Relative lift",
            f"+{prim.lift_pct:.1f}%" if prim.lift_pct >= 0 else f"{prim.lift_pct:.1f}%",
            delta=f"{prim['diff']:+.3f} ord/user",
            delta_color="normal",
            border=False,
        )
        cm_diff = cm_user["diff"]
        st.markdown(
            '<div class="zi-pill-row">'
            + design.pill(f"95% CI: {prim.ci_low:+.3f} to {prim.ci_high:+.3f}", "neutral")
            + design.pill(f"p = {design.fmt_p(prim.p)}", "pos" if prim.p < 0.05 else "warn")
            + design.pill(f"Margin/user: ₹{cm_diff:+.2f}", "neg" if cm_diff < 0 else "pos")
            + "</div>",
            unsafe_allow_html=True,
        )
        st.caption(
            f"Weekly lift faded from {ev['weekly'].lift_pct.iat[0]:.1f}% (Week 1) to "
            f"{abs(round(ev['weekly'].lift_pct.iat[-1], 1)):.1f}% (Week {ev['weekly'].week.iat[-1]}). "
            "See Experiment Analysis for full diagnostics."
        )

# Evidence-based executive decision card
st.markdown("")
night_ev, day_ev, st_df = ev["night"], ev["day"], ev["stores"]
design.decision_card(
    ui.recommendation_headline(ev),
    [
        (
            "1. Store-cost drag",
            f"Night CM/order is {ui.inr(night_ev.cm_per_order, 2)} vs {ui.inr(day_ev.cm_per_order, 2)} by day "
            f"(total {ui.inr(night_ev.full_cm)} since launch). Only {int(st_df.covers_now.sum())} of {len(st_df)} "
            "night stores cover fixed cost today.",
        ),
        (
            "2. Subsidy loses money",
            f"Free delivery lifted night orders/user by {prim.lift_pct:+.1f}%, but variable night margin/user "
            f"fell {design.fmt_inr_exact(abs(cm_user['diff']), 2)}. Weekly lift faded to "
            f"{abs(round(ev['weekly'].lift_pct.iat[-1], 1)):.1f}%.",
        ),
        (
            "3. Fee shifts viability",
            f"At control-group (paid-fee) margin, {int(st_df.covers_paid.sum())} of {len(st_df)} stores cover cost "
            f"if demand holds, and {int(st_df.covers_paid_less_demand.sum())} if demand drops "
            f"{ev['demand_drop']*100:.0f}% (the entire experimental lift).",
        ),
    ],
    "The experiment tested the delivery fee waiver, not closing night operations. Withdrawing free delivery after 8 weeks "
    "may reduce demand differently than the control group experienced, and 8 weeks cannot capture annual seasonality.",
)

# Interactive drill-down (preserves selectbox[0]=City, selectbox[1]=Store for test_dashboard.py)
st.markdown("")
with st.container(border=True):
    st.markdown("### Interactive Drill-Down")
    st.caption("Narrow from city down to store, date, and IST hour using the active global filters.")
    all_cities = ui.query(("city",), filters).dropna(subset=["city"]).sort_values("cm_per_order", ascending=False)
    pick_city, pick_store, pick_date = st.columns(3)
    level, scope = "city", dict(filters)
    city = pick_city.selectbox("City", ["All", *all_cities.city.tolist()], key="drill_city")
    if city != "All":
        level, scope["city"] = "store_id", [city]
        stores = ui.query(("store_id",), scope).store_id.tolist()
        store = pick_store.selectbox("Store", ["All", *stores], key="drill_store")
        if store != "All":
            level, scope["store_id"] = "order_date", store
            dates = ui.query(("order_date",), scope).order_date.tolist()
            day = pick_date.selectbox(
                "Date",
                ["All", *dates],
                format_func=lambda d: d if d == "All" else f"{d:%d %b %Y}",
                key="drill_date",
            )
            if day != "All":
                level, scope["order_date"] = "hour", day
    cols = ["orders", "net_gmv", "aov", "cm_per_order", "repeat_rate_pct", "on_time_pct"]
    detail = ui.query((level,), scope)[[level, *cols]].round(2)
    st.dataframe(
        detail,
        hide_index=True,
        use_container_width=True,
        column_config={
            "orders": st.column_config.NumberColumn("Orders", format="%d"),
            "net_gmv": st.column_config.NumberColumn("Net GMV (₹)", format="₹%,.0f"),
            "aov": st.column_config.NumberColumn("AOV (₹)", format="₹%.2f"),
            "cm_per_order": st.column_config.NumberColumn("CM/order (₹)", format="₹%.2f"),
            "repeat_rate_pct": st.column_config.NumberColumn("Repeat %", format="%.1f%%"),
            "on_time_pct": st.column_config.NumberColumn("On-time %", format="%.1f%%"),
        },
    )
    ui.download(detail, "drill_down")
