"""Demand Forecast — 4-Week Night Orders Outlook."""
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src import design, forecast, ui


@st.cache_data
def _load(modified: float):
    con = ui.cursor()
    return forecast.run(con), forecast.daily_demand(con)


design.page_header(
    "Night Demand Forecast",
    "Rolling-origin validated 28-day night order forecast and profitability scenarios.",
    pills=[
        ("Horizon: 28 days (4 weeks)", "brand"),
        ("Training history: 56 post-launch days", "neutral"),
    ],
)
design.scope_banner(
    "Global dashboard filters do not alter the forecast because daily city-level series require complete, "
    "unfiltered post-launch history. Use the city selector below to inspect each city or company total.",
    tone="info",
)

ui.cursor()
out, history = _load(ui.DB.stat().st_mtime)
history["All cities"] = history.sum(axis=1)
table = out["model_comparison"]
chosen = table[table.selected].model.iat[0]
chosen_row = table[table.selected].iloc[0]

city = st.selectbox("City scope", ["All cities", *[c for c in history.columns if c != "All cities"]], key="fc_city")
future = out["forecast"].query("city == @city")
weeks = out["forecast_weekly"].query("city == @city")[["week", "orders", "low", "high"]]

k = st.columns(4)
k[0].metric("28-day forecast", f"{future.orders.sum():,.0f} orders", help=f"City scope: {city}.", border=False)
k[1].metric("Selected model", chosen.replace("_", " ").title(), help="Simplest model within 5% of lowest WAPE.", border=False)
k[2].metric("Backtest WAPE", f"{chosen_row.wape_pct:.2f}%", help="Across 3 rolling 14-day folds.", border=False)
k[3].metric("Backtest MAE", f"{chosen_row.mae:.2f} ord/day", help=f"RMSE: {chosen_row.rmse:.2f} · Bias: {chosen_row.bias_pct:+.2f}%", border=False)

with st.container(border=True):
    st.markdown(f"### Observed vs 28-Day Forecast — {city}")
    st.caption("Solid line: observed historical night orders · Dashed line: forecast · Shaded band: approximate 80% interval.")
    fig = go.Figure([
        go.Scatter(x=future.date, y=future.high, line=dict(width=0), showlegend=False, hoverinfo="skip"),
        go.Scatter(
            x=future.date, y=future.low, line=dict(width=0), fill="tonexty",
            fillcolor="rgba(11, 107, 77, 0.12)", name="Approx. 80% interval",
        ),
        go.Scatter(x=history.index, y=history[city], line=dict(color=design.TEXT, width=2.2), name="Observed (solid)"),
        go.Scatter(
            x=future.date, y=future.orders,
            line=dict(color=design.PRIMARY, width=2.4, dash="dash"),
            name="Forecast (dashed)",
        ),
    ])
    fig.add_vline(x=history.index.max(), line_dash="dot", line_color=design.MUTED)
    fig.update_yaxes(rangemode="tozero")
    design.style_fig(fig, yaxis_title="Night orders per day", height=360)
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(weeks.round(0), hide_index=True, use_container_width=True)
    ui.download(future.round(1), f"daily_forecast_{city.lower().replace(' ', '_')}")

# Model comparison + Backtest diagnostic
m_col, b_col = st.columns([1.0, 1.2], gap="large")
with m_col:
    with st.container(border=True):
        st.markdown("### Model Selection & Validation")
        st.caption(
            f"Training history: {history.index.min():%d %b %Y} – {history.index.max():%d %b %Y} (56 days). "
            "Validation: 3 rolling-origin folds (origins: 28, 35, 42 days), 14-day test window each."
        )
        st.dataframe(table.round(2), hide_index=True, use_container_width=True)
        st.caption("Rule: simplest model within 5% of the lowest WAPE is selected (baseline: seasonal naive).")

with b_col:
    with st.container(border=True):
        st.markdown("### Backtest Fold Diagnostic")
        test = out["backtest"].query("model == @chosen")
        if city != "All cities":
            test = test[test.city == city]
        test = test.groupby(["origin", "date"], as_index=False)[["actual", "forecast"]].sum()
        fold = st.selectbox("Training days before fold", sorted(test.origin.unique()), key="fc_fold")
        f_df = test[test.origin == fold]
        fig_bt = px.line(
            f_df, x="date", y=["actual", "forecast"],
            color_discrete_map={"actual": design.TEXT, "forecast": design.PRIMARY},
            labels={"date": "", "value": "Night orders", "variable": ""},
        )
        fig_bt.data[1].line.dash = "dash"
        design.style_fig(fig_bt, yaxis_title="Night orders", height=275)
        st.plotly_chart(fig_bt, use_container_width=True)

# 28-day financial scenarios
with st.container(border=True):
    st.markdown("### 28-Day Contribution Scenarios (Illustrative)")
    st.caption(
        "Scenarios are conditional estimates — not guaranteed outcomes. Variable margins come from the last 28 days; "
        "fee-restored scenarios substitute control-group margin."
    )
    cases = out["scenarios"]
    if city != "All cities":
        cases = cases[cases.city == city]
    summary = cases.groupby("scenario", sort=False)[["orders", "store_cost", "contribution"]].sum().reset_index()
    summary["label"] = summary.scenario.str.replace("_", " ").str.replace("pct", "%").str.capitalize()
    bar_colors = [design.POSITIVE if v >= 0 else design.NEGATIVE for v in summary.contribution]
    fig_sc = go.Figure(
        go.Bar(
            x=summary.contribution,
            y=summary.label,
            orientation="h",
            marker=dict(color=bar_colors),
            text=[ui.inr(v) for v in summary.contribution],
            textposition="outside",
            cliponaxis=False,
        )
    )
    fig_sc.add_vline(x=0, line_width=1.2, line_color=design.TEXT)
    pad = max(abs(summary.contribution).max() * 0.3, 10000)
    fig_sc.update_xaxes(range=[min(0, summary.contribution.min()) - pad, max(0, summary.contribution.max()) + pad])
    design.style_fig(fig_sc, xaxis_title="Contribution after store cost (INR)", height=275, show_legend=False, hovermode="y")
    st.plotly_chart(fig_sc, use_container_width=True)
    st.dataframe(summary[["label", "orders", "store_cost", "contribution"]].round(0), hide_index=True, use_container_width=True)

design.scope_banner(
    "Forecast limitations: only 8 weeks of post-launch data exist — too short to test a 28-day backtest directly "
    "or capture holidays and annual seasonality. Intervals assume independent daily errors and exclude price/policy changes.",
    tone="warn",
)
