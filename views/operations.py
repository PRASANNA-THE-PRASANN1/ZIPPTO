"""Operational Performance — Delivery & Reliability."""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import design, ui

filters = ui.sidebar_filters()
period = ui.period_label()
base = {k: v for k, v in filters.items() if k != "hour_band"}


def _where_clause(f: dict, table_map: dict[str, str] | None = None) -> tuple[str, list]:
    clauses, params = ["TRUE"], []
    for col, value in f.items():
        vals = list(value) if isinstance(value, (list, tuple)) else [value]
        if not vals:
            clauses.append("FALSE")
            continue
        ref = table_map.get(col, col) if table_map else col
        clauses.append(f"{ref} IN ({','.join('?' * len(vals))})")
        params += vals
    return " AND ".join(clauses), params


@st.cache_data
def _ops_extras(frozen_filters: tuple, modified: float) -> dict:
    f = {k: list(v) if isinstance(v, tuple) else v for k, v in frozen_filters}
    col_map = {
        "city": "o.city",
        "week_start": "o.week_start",
        "hour_band": "o.hour_band",
        "post_launch": "o.post_launch",
        "experiment_group": "e.experiment_group",
    }
    where_o, params = _where_clause(f, col_map)
    where_v, _ = _where_clause(f)
    con = ui.cursor()
    summary = con.execute(f"""
        SELECT
          avg(o.delivered_minutes) AS avg_del,
          avg(o.promised_minutes) AS avg_prom,
          count(DISTINCT o.rider_id) AS active_riders,
          count(*) * 1.0 / nullif(count(DISTINCT o.rider_id), 0) AS orders_per_rider
        FROM fact_orders o
        LEFT JOIN dim_experiment e USING (customer_id)
        WHERE {where_o}
    """, params).df().iloc[0]
    dist = con.execute(f"""
        SELECT o.is_night, o.delivered_minutes
        FROM fact_orders o
        LEFT JOIN dim_experiment e USING (customer_id)
        WHERE {where_o}
    """, params).df()
    # Refund order share vs refunded GMV share (to clarify the distinction transparently)
    ref_cmp = con.execute(f"""
        SELECT
          is_night,
          100.0 * sum(refunds) / nullif(sum(gmv), 0) AS refund_gmv_pct,
          100.0 * avg((refunds > 0)::INT) AS refunded_orders_pct
        FROM v_order_economics
        WHERE {where_v}
        GROUP BY 1 ORDER BY 1
    """, params).df()
    store_ops = con.execute(f"""
        SELECT
          o.city, o.store_id,
          count(*) AS orders,
          100.0 * avg((o.delivered_minutes <= o.promised_minutes)::INT) AS on_time_pct,
          avg(o.delivered_minutes) AS avg_del_min,
          avg(o.promised_minutes) AS avg_prom_min,
          count(DISTINCT o.rider_id) AS riders
        FROM fact_orders o
        LEFT JOIN dim_experiment e USING (customer_id)
        WHERE {where_o}
        GROUP BY 1, 2 ORDER BY on_time_pct ASC
    """, params).df()
    return {"summary": summary, "dist": dist, "ref_cmp": ref_cmp, "store_ops": store_ops}


design.page_header(
    "Delivery & Operational Reliability",
    "On-time performance, delivery times, refund rates, and rider throughput across day and night.",
    pills=design.filter_pills(filters, period),
)

total = ui.query(filters=filters).iloc[0]
if not total.orders:
    st.info("No delivered orders match the active filter selection.")
    st.stop()

frozen = tuple((k, tuple(v) if isinstance(v, list) else v) for k, v in filters.items())
extras = _ops_extras(frozen, ui.DB.stat().st_mtime)
s = extras["summary"]

k1 = st.columns(3)
k1[0].metric("On-time %", ui.pct(total.on_time_pct), help="Delivered at or before promised_minutes.", border=False)
k1[1].metric("Late %", ui.pct(100.0 - total.on_time_pct), help="Delivered strictly after promised_minutes.", border=False)
k1[2].metric("Refund rate (GMV)", ui.pct(total.refund_rate_pct, 2), help="Refunded GMV ÷ Gross GMV.", border=False)
k2 = st.columns(3)
k2[0].metric("Avg delivered", f"{s.avg_del:.1f} min", help="Mean actual delivered_minutes.", border=False)
k2[1].metric("Avg promised", f"{s.avg_prom:.1f} min", help="Mean promised_minutes.", border=False)
k2[2].metric("Active riders", f"{int(s.active_riders):,}", help=f"Avg {s.orders_per_rider:.1f} delivered orders/rider.", border=False)

# Day vs Night comparison + City service performance
l_col, r_col = st.columns([1.15, 1.0], gap="large")
with l_col:
    with st.container(border=True):
        st.markdown("### On-Time Delivery by City: Night vs Day")
        city_nd = ui.query(("city", "is_night"), base).dropna(subset=["on_time_pct"])
        if city_nd.empty:
            st.info("No city operational data.")
        else:
            city_nd["Period"] = city_nd.is_night.map({True: "Night (00–04)", False: "Day (04–24)"})
            fig_c = px.bar(
                city_nd,
                x="city",
                y="on_time_pct",
                color="Period",
                barmode="group",
                color_discrete_map={"Day (04–24)": design.DAY, "Night (00–04)": design.NIGHT},
                labels={"city": "", "on_time_pct": "On-time %"},
            )
            fig_c.update_yaxes(range=[0, 100])
            design.style_fig(fig_c, yaxis_title="On-time %", height=300)
            st.plotly_chart(fig_c, use_container_width=True)

with r_col:
    with st.container(border=True):
        st.markdown("### Refund Rate: GMV Share vs Order Share")
        st.caption("Official refund rate is **refunded GMV ÷ gross GMV** (not % of orders refunded).")
        rc = extras["ref_cmp"].copy()
        if rc.empty:
            st.info("No refund rows.")
        else:
            rc["Period"] = rc.is_night.map({True: "Night (00–04)", False: "Day (04–24)"})
            st.dataframe(
                rc[["Period", "refund_gmv_pct", "refunded_orders_pct"]].round(2),
                hide_index=True,
                use_container_width=True,
                column_config={
                    "refund_gmv_pct": st.column_config.NumberColumn("Refunded GMV %", format="%.2f%%"),
                    "refunded_orders_pct": st.column_config.NumberColumn("Orders with refund %", format="%.2f%%"),
                },
            )
        w_ref = ui.query(("week_start", "is_night"), base).dropna(subset=["refund_rate_pct"])
        if not w_ref.empty:
            w_ref["Period"] = w_ref.is_night.map({True: "Night (00–04)", False: "Day (04–24)"})
            fig_rw = px.line(
                w_ref,
                x="week_start",
                y="refund_rate_pct",
                color="Period",
                markers=True,
                color_discrete_map={"Day (04–24)": design.DAY, "Night (00–04)": design.NIGHT},
                labels={"week_start": "", "refund_rate_pct": "Refunded GMV %", "Period": ""},
            )
            design.style_fig(fig_rw, title="Weekly Refund Rate (% of GMV)", yaxis_title="% of GMV", height=230)
            st.plotly_chart(fig_rw, use_container_width=True)

# Hourly on-time heatmap
with st.container(border=True):
    st.markdown("### Hourly On-Time Delivery Rate by City (IST)")
    hr = ui.query(("city", "hour"), base).dropna(subset=["hour", "on_time_pct"])
    if hr.empty:
        st.info("No hourly records in this selection.")
    else:
        piv = hr.pivot(index="city", columns="hour", values="on_time_pct").reindex(columns=sorted(hr.hour.unique()))
        fig_hm = go.Figure(
            go.Heatmap(
                z=piv.to_numpy(),
                x=[f"{int(h):02d}:00" for h in piv.columns],
                y=list(piv.index),
                colorscale="RdYlGn",
                zmin=55,
                zmax=95,
                text=[[f"{v:.0f}%" if pd.notna(v) else "—" for v in r] for r in piv.to_numpy()],
                texttemplate="%{text}",
                textfont=dict(size=10),
                hovertemplate="City: %{y}<br>Hour: %{x}<br>On-time: %{z:.1f}%<extra></extra>",
            )
        )
        if any(int(h) < 4 for h in piv.columns):
            fig_hm.add_vrect(x0=-0.5, x1=3.5, line_width=2, line_color=design.NIGHT, fillcolor="rgba(0,0,0,0)")
        design.style_fig(fig_hm, height=260, show_legend=False, hovermode="closest")
        st.plotly_chart(fig_hm, use_container_width=True)

# Delivery time histogram
with st.container(border=True):
    st.markdown("### Delivery Time Distribution (Minutes)")
    dist = extras["dist"].dropna(subset=["delivered_minutes"]).copy()
    if len(dist) > 0:
        dist["Period"] = dist.is_night.map({True: "Night (00–04)", False: "Day (04–24)"})
        # Pre-aggregate bins in Python so minimal data goes to the browser
        bins = dist.groupby(["Period", dist.delivered_minutes.round().astype(int)], as_index=False).size()
        bins.columns = ["Period", "minutes", "orders"]
        fig_d = px.bar(
            bins,
            x="minutes",
            y="orders",
            color="Period",
            barmode="overlay",
            opacity=0.65,
            color_discrete_map={"Day (04–24)": design.DAY, "Night (00–04)": design.NIGHT},
            labels={"minutes": "Delivered minutes", "orders": "Orders", "Period": ""},
        )
        fig_d.add_vline(
            x=float(s.avg_prom),
            line_dash="dash",
            line_color=design.TEXT,
            annotation_text=f"Avg promised: {s.avg_prom:.1f} min",
            annotation_position="top right",
        )
        design.style_fig(fig_d, yaxis_title="Delivered orders", height=290)
        st.plotly_chart(fig_d, use_container_width=True)

# Store-level drill-down
with st.container(border=True):
    st.markdown("### Store-Level Reliability")
    so = extras["store_ops"].copy()
    so["late_pct"] = 100.0 - so.on_time_pct
    st.dataframe(
        so[["city", "store_id", "orders", "on_time_pct", "late_pct", "avg_del_min", "avg_prom_min", "riders"]].round(2),
        hide_index=True,
        use_container_width=True,
        column_config={
            "orders": st.column_config.NumberColumn("Orders", format="%d"),
            "on_time_pct": st.column_config.NumberColumn("On-time %", format="%.1f%%"),
            "late_pct": st.column_config.NumberColumn("Late %", format="%.1f%%"),
            "avg_del_min": st.column_config.NumberColumn("Avg del. (min)", format="%.1f"),
            "avg_prom_min": st.column_config.NumberColumn("Avg prom. (min)", format="%.1f"),
            "riders": st.column_config.NumberColumn("Active riders", format="%d"),
        },
    )
    ui.download(so.round(2), "store_operations")
