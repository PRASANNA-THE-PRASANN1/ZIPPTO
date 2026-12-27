"""Shared dashboard helpers: data access, filters, dataset metadata, and formatting."""
import duckdb
import pandas as pd
import streamlit as st

from src import design
from src.clean import CFG, ROOT
from src.metrics import break_even_orders, kpis
from src.warehouse import connect_readonly

DB = ROOT / CFG["paths"]["db"]
# Preserved aliases for downstream modules/tests, mapped to Zippto Insights palette
NAVY, TEAL = design.TEXT, design.PRIMARY
DAY_COLOR, NIGHT_COLOR = design.DAY, design.NIGHT
POS_COLOR, NEG_COLOR, WARN_COLOR = design.POSITIVE, design.NEGATIVE, design.WARNING
CONTROL_COLOR, FREE_COLOR = design.CONTROL, design.FREE_DELIVERY
BANDS = list(CFG["hour_bands"])

FILTER_DEFAULTS = {
    "period": "Since launch",
    "city": [],
    "hour_band": [],
    "week": [],
    "group": [],
}


@st.cache_resource
def _connection(path: str, modified: float) -> duckdb.DuckDBPyConnection:
    return connect_readonly(path)


@st.cache_resource(show_spinner="First run: downloading and preparing the data")
def _build() -> None:
    from scripts.build import main
    main()


def cursor() -> duckdb.DuckDBPyConnection:
    """A per-call cursor, safe across Streamlit sessions."""
    if not DB.exists():
        try:
            _build()
        except Exception as error:
            st.error(f"Could not build the data ({type(error).__name__}). Run `python scripts/build.py`.")
            st.stop()
    return _connection(str(DB), DB.stat().st_mtime).cursor()


@st.cache_data
def _kpis(group_by: tuple, filters: tuple, modified: float) -> pd.DataFrame:
    return kpis(cursor(), list(group_by), {k: list(v) if isinstance(v, tuple) else v for k, v in filters})


def query(group_by: tuple = (), filters: dict | None = None) -> pd.DataFrame:
    frozen = tuple((k, tuple(v) if isinstance(v, list) else v) for k, v in (filters or {}).items())
    cursor()  # stops early with guidance if the database is missing
    return _kpis(tuple(group_by), frozen, DB.stat().st_mtime)


@st.cache_data
def _options(modified: float) -> dict:
    con = cursor()
    column = lambda sql: [r[0] for r in con.execute(sql).fetchall()]
    bounds = con.execute("SELECT min(order_date)::DATE, max(order_date)::DATE, count(DISTINCT city) FROM fact_orders").fetchone()
    return {
        "city": column("SELECT DISTINCT city FROM fact_orders ORDER BY 1"),
        "week_start": column("SELECT DISTINCT week_start::DATE FROM fact_orders ORDER BY 1"),
        "date_min": bounds[0],
        "date_max": bounds[1],
        "n_cities": bounds[2],
    }


def dataset_meta_sidebar() -> None:
    """Compact factual dataset card inside the persistent sidebar."""
    cursor()
    opts = _options(DB.stat().st_mtime)
    with st.sidebar:
        html = (
            '<div class="zi-meta-card">'
            "<strong>Data Coverage</strong><br/>"
            f"{opts['date_min']:%d %b %Y} – {opts['date_max']:%d %b %Y}<br/>"
            f"{opts['n_cities']} cities · 16 weeks<br/>"
            "Night: 00:00–04:00 IST"
            "</div>"
        )
        st.markdown(html, unsafe_allow_html=True)


def reset_filters() -> None:
    for key, default in FILTER_DEFAULTS.items():
        st.session_state[key] = list(default) if isinstance(default, list) else default


def has_active_filters() -> bool:
    return (
        st.session_state.get("period", "Since launch") != "Since launch"
        or bool(st.session_state.get("city"))
        or bool(st.session_state.get("hour_band"))
        or bool(st.session_state.get("week"))
        or bool(st.session_state.get("group"))
    )


def sidebar_filters(*, show_note: str | None = None) -> dict:
    """Global filters. An empty selection means all values."""
    cursor()
    options = _options(DB.stat().st_mtime)
    with st.sidebar:
        st.markdown('<div class="zi-divider-label">Global Filters</div>', unsafe_allow_html=True)
        period = st.radio(
            "Period",
            ["Since launch", "Before launch", "All 16 weeks"],
            key="period",
            help="Post-launch starts 28 Sep 2026, 00:00 IST (Weeks 9–16).",
        )
        picks = {
            "city": st.multiselect("City", options["city"], key="city", placeholder="All cities"),
            "hour_band": st.multiselect(
                "Hour band",
                BANDS,
                key="hour_band",
                format_func=lambda b: f"{b.title()} ({CFG['hour_bands'][b][0]:02d}–{CFG['hour_bands'][b][1]:02d})",
                placeholder="All hours",
            ),
            "week_start": st.multiselect(
                "Week starting",
                options["week_start"],
                key="week",
                format_func=lambda d: f"{d:%d %b %Y}",
                placeholder="All weeks",
            ),
            "experiment_group": st.multiselect(
                "Experiment group",
                ["free_delivery", "control"],
                key="group",
                format_func=lambda g: g.replace("_", " ").title(),
                placeholder="Both groups",
            ),
        }
        st.button("Reset filters", on_click=reset_filters, use_container_width=True, key="reset_filters_btn")
        if show_note:
            st.caption(show_note)
    filters = {k: v for k, v in picks.items() if v}
    if period != "All 16 weeks":
        filters["post_launch"] = period == "Since launch"
    return filters


def period_label() -> str:
    return st.session_state.get("period", "Since launch")


def inr(value: float, digits: int = 0) -> str:
    """Indian-format rupees, using lakh and crore for large amounts."""
    if pd.isna(value):
        return "n/a"
    sign, v = ("−" if value < 0 else ""), abs(value)
    if v >= 1e7:
        return f"{sign}₹{v / 1e7:.2f} cr"
    if v >= 1e5:
        return f"{sign}₹{v / 1e5:.2f} lakh"
    return f"{sign}₹{v:,.{digits}f}"


def pct(value: float, digits: int = 1) -> str:
    return "n/a" if pd.isna(value) else f"{value:.{digits}f}%"


def kpi_cards(row: pd.Series) -> None:
    """Backward-compatible KPI grid helper."""
    cards = [
        ("Orders", "n/a" if pd.isna(row.orders) else f"{int(row.orders):,}"),
        ("Gross GMV", inr(row.gross_gmv)),
        ("Net GMV", inr(row.net_gmv)),
        ("AOV", inr(row.aov, 2)),
        ("Margin per order", inr(row.cm_per_order, 2)),
        ("Repeat rate", pct(row.repeat_rate_pct)),
        ("On time", pct(row.on_time_pct)),
    ]
    for line in (cards[:4], cards[4:]):
        for col, (label, value) in zip(st.columns(4), line):
            col.metric(label, value, border=False)


def download(frame: pd.DataFrame, name: str, label: str = "Export CSV") -> None:
    st.download_button(label, frame.to_csv(index=False), f"{name}.csv", "text/csv", key=name)


def waterfall_steps(row: pd.Series) -> dict[str, float]:
    """GMV to contribution margin; the steps sum to full_cm."""
    paid = row.gross_gmv - row.discounts
    return {
        "Gross GMV": row.gross_gmv,
        "Discounts": -row.discounts,
        "Cost of goods": -(paid - (row.net_revenue - row.delivery_fees)),
        "Delivery fees": row.delivery_fees,
        "Rider": -row.rider_cost,
        "Packaging": -row.packaging_cost,
        "Night store cost": -row.fixed_cost,
    }


def store_table(filters: dict) -> pd.DataFrame:
    """Night economics per store against break-even, at the current fee mix and at paid fees."""
    base = {k: v for k, v in filters.items() if k in ("city", "week_start")}
    base.update(is_night=True, post_launch=True)
    nights = query(("store_id", "order_date"), base).groupby("store_id").size()
    cost = cursor().execute("SELECT max(night_cost) FROM cost_params").fetchone()[0]
    out = query(("city", "store_id"), base).set_index("store_id")
    paid = query(("store_id",), {**base, "experiment_group": "control"}).set_index("store_id")
    out["orders_per_night"] = out.orders / nights
    for name, margin in [("current", out.variable_cm_per_order), ("paid", paid.variable_cm_per_order)]:
        out[f"break_even_{name}"] = margin.reindex(out.index).map(lambda v: break_even_orders(cost, v))
    out["covers_cost_now"] = out.orders_per_night >= out.break_even_current
    out["covers_cost_paid_fee"] = out.orders_per_night >= out.break_even_paid
    return out.reset_index()[[
        "city", "store_id", "orders_per_night", "break_even_current",
        "break_even_paid", "full_cm", "covers_cost_now", "covers_cost_paid_fee",
    ]]


@st.cache_data
def executive_evidence(modified: float) -> dict:
    """Shared evidence summary powering Executive Overview and CFO Memo (matches scripts/report.py)."""
    from src import customers, experiment

    con = cursor()
    night_row = query(filters={"post_launch": True, "is_night": True}).iloc[0]
    day_row = query(filters={"post_launch": True, "is_night": False}).iloc[0]
    cost = con.execute("SELECT max(night_cost) FROM cost_params").fetchone()[0]
    nights = con.execute("SELECT count(DISTINCT order_date) FROM fact_store_night").fetchone()[0]
    stores = query(("city", "store_id"), {"post_launch": True, "is_night": True})
    paid = query(("store_id",), {"post_launch": True, "is_night": True, "experiment_group": "control"}).set_index("store_id")
    stores["orders_per_night"] = stores.orders / nights
    stores["break_even_paid"] = stores.store_id.map(paid.variable_cm_per_order.map(lambda v: break_even_orders(cost, v)))
    stores["covers_now"] = stores.full_cm >= 0
    stores["covers_paid"] = stores.orders_per_night >= stores.break_even_paid
    exp_report, weekly = experiment.run(con)
    outcomes = pd.DataFrame(exp_report["outcomes"]).set_index("metric")
    drop = outcomes.lift_pct["night_orders_per_user"] / (100 + outcomes.lift_pct["night_orders_per_user"])
    stores["covers_paid_less_demand"] = stores.orders_per_night * (1 - drop) >= stores.break_even_paid
    by_city = stores.groupby("city")[["covers_now", "covers_paid", "covers_paid_less_demand"]].mean()
    decision = {
        c: "Keep" if r.covers_paid_less_demand > 0.5 else "Test" if r.covers_paid > 0.5 else "Close"
        for c, r in by_city.iterrows()
    }
    people = customers.behaviour_table(con)
    spill = customers.randomised_spillover(people)
    return {
        "night": night_row,
        "day": day_row,
        "stores": stores,
        "decision": decision,
        "demand_drop": drop,
        "experiment": exp_report,
        "weekly": weekly,
        "outcomes": outcomes,
        "segments": customers.segments(people),
        "spill": spill,
    }


def city_decision_matrix(ev: dict) -> pd.DataFrame:
    """Evidence-linked city operating decision table (no invented weights or scores)."""
    st_df = ev["stores"]
    night_city = query(("city",), {"post_launch": True, "is_night": True}).set_index("city")
    drop_pct = round(ev["demand_drop"] * 100)
    cov_col = f"Stores covering (Now / Paid / Paid −{drop_pct}%)"
    rows = []
    for city in sorted(ev["decision"]):
        sub = st_df[st_df.city == city]
        action = ev["decision"][city]
        now_n, paid_n, drop_n = int(sub.covers_now.sum()), int(sub.covers_paid.sum()), int(sub.covers_paid_less_demand.sum())
        total_s = len(sub)
        rationale = {
            "Keep": f"{drop_n}/{total_s} stores cover cost at paid fee even after −{drop_pct}% demand.",
            "Test": f"{paid_n}/{total_s} cover cost at paid fee if demand holds; {drop_n}/{total_s} if lift vanishes.",
            "Close": f"{paid_n}/{total_s} cover cost at paid fee with unchanged demand.",
        }[action]
        nc = night_city.loc[city]
        rows.append({
            "City": city,
            "Night orders": int(nc.orders),
            "Night CM / order (₹)": round(float(nc.cm_per_order), 2),
            "Night repeat %": round(float(nc.repeat_rate_pct), 1),
            "Night on-time %": round(float(nc.on_time_pct), 1),
            cov_col: f"{now_n}/{total_s} · {paid_n}/{total_s} · {drop_n}/{total_s}",
            "Recommended action": action,
            "Evidence-based rationale": rationale,
        })
    return pd.DataFrame(rows).sort_values("Night CM / order (₹)", ascending=False).reset_index(drop=True)


def recommendation_headline(ev: dict) -> str:
    def _names(action: str) -> str:
        return " and ".join(c for c, a in ev["decision"].items() if a == action)

    parts = ["end free night delivery"]
    for action, verb in [
        ("Keep", "keep night operations in"),
        ("Test", "run a time-limited paid-fee test in"),
        ("Close", "close night operations in"),
    ]:
        if _names(action):
            parts.append(f"{verb} {_names(action)}")
    return "Restructure: " + "; ".join(parts) + "."
