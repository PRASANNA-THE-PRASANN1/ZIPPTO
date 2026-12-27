"""Unit Economics — Is the night shift profitable?"""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import design, ui
from src.metrics import break_even_orders

filters = ui.sidebar_filters()
period = ui.period_label()
base = {k: v for k, v in filters.items() if k != "hour_band"}

design.page_header(
    "Unit Economics — Is the night shift profitable?",
    "Reconciling Gross GMV to Contribution Margin across hours, cities, and fixed night-store costs.",
    pills=design.filter_pills(filters, period),
)

# Waterfall selector + headline reconciliation strip
choice = st.radio(
    "Waterfall scope",
    ["Night", "Day", "Selection"],
    horizontal=True,
    key="econ_waterfall_scope",
)
scope = filters if choice == "Selection" else {**base, "is_night": choice == "Night"}
row = ui.query(filters=scope).iloc[0]
if not row.orders:
    st.info("No delivered orders match this selection. Night delivery launched on 28 Sep 2026.")
    st.stop()

k1 = st.columns(3)
k1[0].metric("Gross GMV", ui.inr(row.gross_gmv), help=design.fmt_inr_exact(row.gross_gmv), border=False)
k1[1].metric("Refunds", ui.inr(row.refunds), help="Linked refund adjustments (not deducted from official CM).", border=False)
k1[2].metric("Net GMV", ui.inr(row.net_gmv), help="Gross GMV minus linked refunds.", border=False)
k2 = st.columns(2)
k2[0].metric("Contribution Margin", ui.inr(row.full_cm), help="Total net revenue − rider − packaging − store cost.", border=False)
k2[1].metric(
    "Contribution Margin / Order",
    ui.inr(row.cm_per_order, 2),
    help=f"Before store cost: {ui.inr(row.variable_cm_per_order, 2)} · "
         f"Refund-adjusted sensitivity: {ui.inr(row.refund_adjusted_cm_per_order, 2)}",
    border=False,
)

with st.container(border=True):
    st.markdown("### From Gross GMV to Contribution Margin")
    steps = ui.waterfall_steps(row)
    fig = go.Figure(
        go.Waterfall(
            x=[*steps, "Contribution"],
            y=[*steps.values(), 0],
            measure=["relative"] * len(steps) + ["total"],
            increasing={"marker": {"color": design.POSITIVE}},
            decreasing={"marker": {"color": design.NEGATIVE}},
            totals={"marker": {"color": design.TEXT}},
            connector={"line": {"color": "#DCE3DE", "width": 1}},
            text=[design.fmt_inr_exact(v, 0) for v in steps.values()] + [design.fmt_inr_exact(row.full_cm, 0)],
            textposition="outside",
        )
    )
    design.style_fig(fig, yaxis_title="INR", height=360, show_legend=False, hovermode="x")
    st.plotly_chart(fig, use_container_width=True)
    st.caption(
        f"Exact reconciliation: Gross GMV ({design.fmt_inr_exact(row.gross_gmv, 0)}) → "
        f"Discounts (−{design.fmt_inr_exact(row.discounts, 0)}) → Net Revenue ({design.fmt_inr_exact(row.net_revenue, 0)}, "
        f"incl. delivery fees {design.fmt_inr_exact(row.delivery_fees, 0)}) → Rider (−{design.fmt_inr_exact(row.rider_cost, 0)}) → "
        f"Packaging (−{design.fmt_inr_exact(row.packaging_cost, 0)}) → Night Store Cost (−{design.fmt_inr_exact(row.fixed_cost, 0)}) = "
        f"**{design.fmt_inr_exact(row.full_cm, 2)}**. Refund-adjusted sensitivity: {ui.inr(row.refund_adjusted_cm_per_order, 2)}/order."
    )

# City profitability + Cost breakdown
c_left, c_right = st.columns([1.18, 1.0], gap="large")
with c_left:
    with st.container(border=True):
        st.markdown("### City Profitability: Night vs Day")
        city_nd = ui.query(("city", "is_night"), base).dropna(subset=["cm_per_order"])
        if city_nd.empty:
            st.info("No city economics in this selection.")
        else:
            city_nd["Period"] = city_nd.is_night.map({True: "Night (00–04)", False: "Day (04–24)"})
            fig_cd = px.bar(
                city_nd.sort_values(["is_night", "cm_per_order"], ascending=[False, True]),
                x="cm_per_order",
                y="city",
                color="Period",
                barmode="group",
                orientation="h",
                color_discrete_map={"Day (04–24)": design.DAY, "Night (00–04)": design.NIGHT},
                labels={"cm_per_order": "CM per order (INR)", "city": ""},
            )
            fig_cd.add_vline(x=0, line_width=1.3, line_color=design.TEXT)
            design.style_fig(fig_cd, xaxis_title="Contribution margin per order (INR)", height=320, hovermode="y")
            st.plotly_chart(fig_cd, use_container_width=True)
            pivot_tbl = (
                city_nd.pivot(index="city", columns="Period", values="cm_per_order")
                .join(city_nd.groupby("city").orders.sum().rename("Total orders"))
                .reset_index()
                .round(2)
            )
            st.dataframe(pivot_tbl, hide_index=True, use_container_width=True)

with c_right:
    with st.container(border=True):
        st.markdown("### Cost Breakdown per Delivered Order")
        cost_nd = ui.query(("city", "is_night"), scope).dropna(subset=["orders"])
        cost_nd = cost_nd[cost_nd.orders > 0].copy()
        if cost_nd.empty:
            st.info("No cost rows in this selection.")
        else:
            cost_nd["label"] = cost_nd.city + " · " + cost_nd.is_night.map({True: "Night", False: "Day"})
            cost_nd["Rider"] = cost_nd.rider_cost / cost_nd.orders
            cost_nd["Packaging"] = cost_nd.packaging_cost / cost_nd.orders
            cost_nd["Store fixed"] = cost_nd.fixed_cost / cost_nd.orders
            melted = cost_nd.melt(
                id_vars="label",
                value_vars=["Rider", "Packaging", "Store fixed"],
                var_name="Component",
                value_name="INR per order",
            )
            fig_cost = px.bar(
                melted,
                x="label",
                y="INR per order",
                color="Component",
                barmode="stack",
                color_discrete_map={
                    "Rider": design.NIGHT,
                    "Packaging": design.DAY,
                    "Store fixed": design.NEGATIVE,
                },
                labels={"label": ""},
            )
            design.style_fig(fig_cost, yaxis_title="INR per order", height=320)
            st.plotly_chart(fig_cost, use_container_width=True)
            st.caption("Rider cost: ₹58 (00–03 IST), ₹42 (04–05, 22–23 IST), ₹34 (06–21 IST). Packaging: ₹7/order.")

# Hourly economics heatmap
with st.container(border=True):
    st.markdown("### Hourly Contribution Margin by City (IST)")
    st.caption("Highlighted 00–03 band marks the Night Owl midnight-to-4 AM window.")
    hr_grid = ui.query(("city", "hour"), base).dropna(subset=["hour", "cm_per_order"])
    if hr_grid.empty:
        st.info("No hourly records in this selection.")
    else:
        metric_hm = st.radio(
            "Heatmap metric",
            ["CM per order (INR)", "Delivered orders"],
            horizontal=True,
            label_visibility="collapsed",
            key="econ_hm_metric",
        )
        val_col = "cm_per_order" if metric_hm.startswith("CM") else "orders"
        heat = hr_grid.pivot(index="city", columns="hour", values=val_col)
        heat = heat.reindex(columns=sorted(heat.columns))
        fig_hm = go.Figure(
            go.Heatmap(
                z=heat.to_numpy(),
                x=[f"{int(h):02d}:00" for h in heat.columns],
                y=list(heat.index),
                colorscale="RdYlGn" if val_col == "cm_per_order" else [[0, "#EFF3F0"], [1, design.PRIMARY]],
                zmid=0 if val_col == "cm_per_order" else None,
                text=[[f"{v:.0f}" if pd.notna(v) else "—" for v in r] for r in heat.to_numpy()],
                texttemplate="%{text}",
                textfont=dict(size=10),
                hovertemplate="City: %{y}<br>Hour: %{x}<br>Value: %{z:,.2f}<extra></extra>",
            )
        )
        if any(int(h) < 4 for h in heat.columns):
            fig_hm.add_vrect(x0=-0.5, x1=3.5, line_width=2, line_color=design.NIGHT, fillcolor="rgba(0,0,0,0)")
        design.style_fig(fig_hm, height=270, show_legend=False, hovermode="closest")
        st.plotly_chart(fig_hm, use_container_width=True)
        ui.download(hr_grid.round(2), "hourly_economics")

# Fixed-cost utilization & Break-even table
with st.container(border=True):
    st.markdown("### Fixed-Cost Utilization & Store Break-Even")
    st.caption(
        "Since launch, eligible night-enabled stores incur INR 2,300 per store-night regardless of order volume. "
        "Zero-order nights remain in the ledger. Only city and week filters apply to store-night counts."
    )
    sn_base = {**{k: v for k, v in base.items() if k in ("city", "week_start")}, "is_night": True, "post_launch": True}
    sn_rows = ui.query(("order_date", "store_id"), sn_base)
    if sn_rows.empty:
        st.info("No eligible store-nights in this selection.")
    else:
        eligible = len(sn_rows)
        with_orders = int((sn_rows.orders > 0).sum())
        without_orders = int((sn_rows.orders == 0).sum())
        total_fixed = float(sn_rows.fixed_cost.sum())
        total_orders = float(sn_rows.orders.sum())
        u1 = st.columns(3)
        u1[0].metric("Eligible store-nights", f"{eligible:,}", border=False)
        u1[1].metric("With orders", f"{with_orders:,}", border=False)
        u1[2].metric("Zero-order nights", f"{without_orders:,}", border=False)
        u2 = st.columns(2)
        u2[0].metric("Total fixed cost", ui.inr(total_fixed), border=False)
        u2[1].metric(
            "Fixed cost / order",
            ui.inr(total_fixed / total_orders, 2) if total_orders > 0 else "n/a",
            border=False,
        )
        stores = ui.store_table(filters)
        if not stores.empty:
            s_cols = st.columns(2)
            s_cols[0].metric("Stores covering cost now", f"{int(stores.covers_cost_now.sum())} of {len(stores)}", border=False)
            s_cols[1].metric("Covering cost at paid fee (unchanged demand)", f"{int(stores.covers_cost_paid_fee.sum())} of {len(stores)}", border=False)
            st.dataframe(
                stores.sort_values("full_cm", ascending=False).round(1),
                hide_index=True,
                use_container_width=True,
                column_config={
                    "city": "City",
                    "store_id": "Store",
                    "orders_per_night": st.column_config.NumberColumn("Orders / night", format="%.1f"),
                    "break_even_current": "Break-even (now)",
                    "break_even_paid": "Break-even (paid fee)",
                    "full_cm": st.column_config.NumberColumn("Contribution (₹)", format="₹%,.0f"),
                    "covers_cost_now": "Covers now",
                    "covers_cost_paid_fee": "Covers (paid fee)",
                },
            )
            ui.download(stores.round(2), "night_stores_break_even")

# Interactive break-even simulator (keeps number_input[2] as variable margin for test_dashboard.py)
with st.container(border=True):
    st.markdown("### Break-Even Scenario Simulator")
    st.caption("Illustrative estimate (not observed data). Defaults reflect actual night averages since launch.")
    night = ui.query(filters={"is_night": True, "post_launch": True}).iloc[0]
    sn_all = ui.query(("store_id", "order_date"), {"is_night": True, "post_launch": True})
    x, y, z = st.columns(3)
    cost = x.number_input("Store cost per night (₹)", 0.0, value=float(night.fixed_cost / len(sn_all)), step=100.0)
    volume = y.number_input("Orders per store-night", 0.0, value=float(night.orders / len(sn_all)), step=1.0)
    margin = z.number_input("Margin per order before store cost (₹)", value=float(night.variable_cm_per_order), step=1.0)
    needed = break_even_orders(cost, margin)
    p_col, q_col = st.columns(2)
    p_col.metric("Break-even orders per store-night", "Not reachable" if needed is None else needed, border=False)
    q_col.metric("Projected profit per store-night", ui.inr(volume * margin - cost), border=False)
