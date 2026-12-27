"""Segments, daytime spillover and night cohorts."""
import duckdb
import pandas as pd

from src.experiment import C, T, mean_effect

BEHAVIOUR_SQL = """
WITH agg AS (
  SELECT customer_id,
    count(*) FILTER (WHERE NOT post_launch AND NOT is_night) AS pre_day_orders,
    count(*) FILTER (WHERE post_launch AND NOT is_night) AS post_day_orders,
    count(*) FILTER (WHERE post_launch AND is_night) AS post_night_orders,
    coalesce(sum(gmv) FILTER (WHERE NOT post_launch AND NOT is_night), 0) AS pre_day_gmv,
    coalesce(sum(gmv) FILTER (WHERE post_launch AND NOT is_night), 0) AS post_day_gmv
  FROM fact_orders GROUP BY customer_id
),
bounds AS (SELECT min(order_date)::DATE AS first_day FROM fact_orders)
SELECT c.customer_id, e.experiment_group,
  c.signup_date::DATE <= b.first_day AS full_history,
  coalesce(pre_day_orders, 0) AS pre_day_orders, coalesce(post_day_orders, 0) AS post_day_orders,
  coalesce(post_night_orders, 0) AS post_night_orders,
  coalesce(pre_day_gmv, 0) AS pre_day_gmv, coalesce(post_day_gmv, 0) AS post_day_gmv
FROM dim_customers c
LEFT JOIN dim_experiment e USING (customer_id)
LEFT JOIN agg USING (customer_id)
CROSS JOIN bounds b
"""


def behaviour_table(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """One row per customer with segment and daytime change."""
    df = con.execute(BEHAVIOUR_SQL).df()
    night, day = df.post_night_orders > 0, df.post_day_orders > 0
    df["segment"] = "inactive"
    df.loc[day & ~night, "segment"] = "day_only"
    df.loc[night & ~day, "segment"] = "night_only"
    df.loc[night & day, "segment"] = "both"
    df["night_repeat"] = df.post_night_orders >= 2
    df["day_change"] = df.post_day_orders - df.pre_day_orders
    df["day_gmv_change"] = df.post_day_gmv - df.pre_day_gmv
    return df


def segments(df: pd.DataFrame) -> pd.DataFrame:
    cols = ["pre_day_orders", "post_day_orders", "post_night_orders", "post_day_gmv"]
    out = df.groupby("segment")[cols].mean()
    out.insert(0, "customers", df.segment.value_counts())
    return out.reset_index()


def night_vs_other(df: pd.DataFrame) -> list[dict]:
    """Descriptive only: change in daytime behaviour, night users minus others.
    Customers who joined after the data starts are excluded (shorter pre window)."""
    base = df[df.full_history]
    night = base.post_night_orders > 0
    return [{"metric": m, "night_users": int(night.sum()), "other_users": int((~night).sum()),
             "pre_night_users": float(base[night][f"pre_{m}"].mean()),
             "pre_others": float(base[~night][f"pre_{m}"].mean()),
             **{k: float(v) for k, v in mean_effect(base[night][c], base[~night][c]).items()
                if k in ("diff", "ci_low", "ci_high", "p")}}
            for m, c in [("day_orders", "day_change"), ("day_gmv", "day_gmv_change")]]


def randomised_spillover(df: pd.DataFrame) -> list[dict]:
    """Causal effect of the free night delivery offer on daytime purchasing."""
    a = df[df.experiment_group.notna()]
    return [{"metric": m, **{k: float(v) for k, v in mean_effect(
        a[a.experiment_group == T][m], a[a.experiment_group == C][m]).items()}}
        for m in ["post_day_orders", "post_day_gmv", "day_change"]]


def cohorts(con: duckdb.DuckDBPyConnection, windows: tuple[int, ...] = (14, 28)) -> pd.DataFrame:
    """Repeat night ordering within N days of the first night order.
    A customer counts only if the data covers their whole window."""
    parts = [f"""
      SELECT {days} AS window_days, date_trunc('week', first_at)::DATE AS cohort_week,
        count(*) AS customers, 100.0 * avg(repeated::INT) AS repeat_pct
      FROM (
        SELECT f.customer_id, f.first_at,
          bool_or(o.created_at > f.first_at
                  AND o.created_at < f.first_at + INTERVAL {days} DAY) AS repeated
        FROM first_night f JOIN night o USING (customer_id), last_seen l
        WHERE f.first_at + INTERVAL {days} DAY <= l.end_at
        GROUP BY ALL
      ) GROUP BY ALL""" for days in map(int, windows)]
    return con.execute(f"""
      WITH night AS (SELECT customer_id, created_at FROM fact_orders WHERE post_launch AND is_night),
      first_night AS (SELECT customer_id, min(created_at) AS first_at FROM night GROUP BY 1),
      last_seen AS (SELECT max(order_date) + INTERVAL 1 DAY AS end_at FROM fact_orders)
      {' UNION ALL '.join(parts)} ORDER BY window_days, cohort_week""").df()
