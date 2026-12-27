"""Intention-to-treat readout of the night free-delivery experiment."""
import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest

from src.clean import CFG

T, C = "free_delivery", "control"

CUSTOMER_SQL = """
WITH agg AS (
  SELECT customer_id,
    count(*) FILTER (WHERE post_launch AND is_night) AS night_orders,
    coalesce(sum(gmv) FILTER (WHERE post_launch AND is_night), 0) AS night_gmv,
    coalesce(sum(net_revenue - rider_cost - packaging_cost) FILTER (WHERE post_launch AND is_night), 0) AS night_cm,
    coalesce(sum(net_revenue - rider_cost - packaging_cost) FILTER (WHERE post_launch), 0) AS total_cm,
    count(*) FILTER (WHERE NOT post_launch) AS pre_orders,
    coalesce(sum(gmv) FILTER (WHERE NOT post_launch), 0) AS pre_gmv
  FROM v_order_economics GROUP BY customer_id
)
SELECT e.customer_id, e.experiment_group, c.city,
  date_diff('day', c.signup_date::DATE, p.launch::DATE) AS tenure_days,
  coalesce(night_orders, 0) AS night_orders, coalesce(night_gmv, 0) AS night_gmv,
  coalesce(night_cm, 0) AS night_cm, coalesce(total_cm, 0) AS total_cm,
  coalesce(pre_orders, 0) AS pre_orders, coalesce(pre_gmv, 0) AS pre_gmv
FROM dim_experiment e
LEFT JOIN dim_customers c USING (customer_id)
LEFT JOIN agg USING (customer_id)
CROSS JOIN cost_params p
ORDER BY e.customer_id
"""


def customer_table(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """One row per assigned customer, including those with no orders."""
    df = con.execute(CUSTOMER_SQL).df()
    df["converted"] = (df.night_orders > 0).astype(int)
    df["pre_active"] = (df.pre_orders > 0).astype(int)
    df["pre_aov"] = df.pre_gmv / df.pre_orders.where(df.pre_orders > 0)
    return df


def smd(a: pd.Series, b: pd.Series) -> float:
    pooled = np.sqrt((a.var() + b.var()) / 2)
    return float((a.mean() - b.mean()) / pooled) if pooled > 0 else 0.0


def randomisation(df: pd.DataFrame) -> dict:
    t, c = df[df.experiment_group == T], df[df.experiment_group == C]
    values = {m: (t[m], c[m]) for m in ["tenure_days", "pre_orders", "pre_gmv", "pre_aov", "pre_active"]}
    for city in sorted(df.city.dropna().unique()):
        values[f"city_{city}"] = (t.city.eq(city).astype(int), c.city.eq(city).astype(int))
    balance = [dict(metric=k, treatment=float(a.mean()), control=float(b.mean()), smd=smd(a, b))
               for k, (a, b) in values.items()]
    return {"treatment_n": len(t), "control_n": len(c),
            "srm_p": float(stats.chisquare([len(t), len(c)]).pvalue),
            "duplicate_assignments": int(df.customer_id.duplicated().sum()),
            "max_abs_smd": max(abs(r["smd"]) for r in balance), "balance": balance}


def mean_effect(t: pd.Series, c: pd.Series) -> dict:
    """Welch difference in means with 95% CI; relative lift CI by delta method."""
    diff = t.mean() - c.mean()
    res = stats.ttest_ind(t, c, equal_var=False)
    ci = res.confidence_interval()
    ratio = t.mean() / c.mean()
    se = abs(ratio) * np.sqrt(t.var() / len(t) / t.mean() ** 2 + c.var() / len(c) / c.mean() ** 2)
    return dict(treatment=t.mean(), control=c.mean(), diff=diff, ci_low=ci.low, ci_high=ci.high,
                lift_pct=100 * (ratio - 1), lift_ci_low=100 * (ratio - 1 - 1.96 * se),
                lift_ci_high=100 * (ratio - 1 + 1.96 * se), p=res.pvalue)


def conversion_effect(t: pd.Series, c: pd.Series) -> dict:
    counts, n = [t.sum(), c.sum()], [len(t), len(c)]
    low, high = confint_proportions_2indep(counts[0], n[0], counts[1], n[1], method="wald")
    return dict(treatment=t.mean(), control=c.mean(), diff=t.mean() - c.mean(), ci_low=low, ci_high=high,
                lift_pct=100 * (t.mean() / c.mean() - 1), p=proportions_ztest(counts, n)[1])


def ratio_effect(df: pd.DataFrame, num: str, den: str, reps: int = 2000) -> dict:
    """Customer-level bootstrap for order-weighted ratios such as AOV."""
    rng = np.random.default_rng(CFG["seed"])
    point, draws = [], []
    for group in (T, C):
        x = df.loc[df.experiment_group == group, [num, den]].to_numpy(float)
        point.append(x[:, 0].sum() / x[:, 1].sum())
        sums = np.array([x[rng.integers(0, len(x), len(x))].sum(axis=0) for _ in range(reps)])
        draws.append(sums[:, 0] / sums[:, 1])
    delta = draws[0] - draws[1]
    p = min(1.0, 2 * (min((delta <= 0).sum(), (delta >= 0).sum()) + 1) / (reps + 1))
    low, high = np.percentile(delta, [2.5, 97.5])
    return dict(treatment=point[0], control=point[1], diff=point[0] - point[1], ci_low=low, ci_high=high,
                lift_pct=100 * (point[0] / point[1] - 1), p=p)


def outcomes(df: pd.DataFrame) -> list[dict]:
    t, c = df[df.experiment_group == T], df[df.experiment_group == C]
    rows = {
        "night_orders_per_user": mean_effect(t.night_orders, c.night_orders),
        "night_conversion": conversion_effect(t.converted, c.converted),
        "night_aov": ratio_effect(df, "night_gmv", "night_orders"),
        "night_cm_per_order": ratio_effect(df, "night_cm", "night_orders"),
        "night_cm_per_user": mean_effect(t.night_cm, c.night_cm),
        "total_cm_per_user": mean_effect(t.total_cm, c.total_cm),
    }
    out = [{"metric": k, "role": "primary" if i == 0 else "secondary",
            **{key: float(v) for key, v in r.items()}} for i, (k, r) in enumerate(rows.items())]
    for row, p_holm in zip(out[1:], multipletests([r["p"] for r in out[1:]], method="holm")[1]):
        row["p_holm"] = float(p_holm)
    return out


def exposure(con: duckdb.DuckDBPyConnection) -> list[dict]:
    """Delivery fees actually charged after launch, by group and period."""
    return con.execute("""
        SELECT experiment_group, is_night, count(*) AS orders, avg(delivery_fee) AS mean_fee,
          100.0 * avg((delivery_fee = 0)::INT) AS free_pct
        FROM v_order_economics WHERE post_launch GROUP BY ALL ORDER BY ALL""").df().to_dict("records")


def novelty(con: duckdb.DuckDBPyConnection, df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Weekly lift, plus a test on per-customer weekly slopes (handles repeated measures)."""
    orders = con.execute("""
        SELECT o.customer_id, date_diff('day', p.launch::DATE, o.order_date) // 7 + 1 AS week, count(*) AS n
        FROM v_order_economics o CROSS JOIN cost_params p WHERE post_launch AND is_night GROUP BY ALL""").df()
    panel = (orders.pivot(index="customer_id", columns="week", values="n")
             .reindex(df.customer_id).fillna(0))
    group = df.experiment_group.to_numpy()
    weekly = pd.DataFrame([{"week": int(w), **mean_effect(panel[w][group == T], panel[w][group == C])}
                           for w in panel.columns])
    x = panel.columns.to_numpy(float) - panel.columns.to_numpy(float).mean()
    slope = pd.Series(panel.to_numpy() @ x / (x @ x), index=panel.index)
    res = stats.ttest_ind(slope[group == T], slope[group == C], equal_var=False)
    ci = res.confidence_interval()
    return weekly, dict(lift_change_per_week=float(slope[group == T].mean() - slope[group == C].mean()),
                        ci_low=float(ci.low), ci_high=float(ci.high), p=float(res.pvalue))


def run(con: duckdb.DuckDBPyConnection) -> tuple[dict, pd.DataFrame]:
    df = customer_table(con)
    results = outcomes(df)
    weekly, trend = novelty(con, df)
    by_name = {r["metric"]: r for r in results}
    n_treated = int((df.experiment_group == T).sum())
    commercial = {f"incremental_{k}_inr": by_name[f"{k}_per_user"]["diff"] * n_treated
                  for k in ("night_cm", "total_cm")}
    return {"randomisation": randomisation(df), "exposure": exposure(con), "outcomes": results,
            "novelty": trend, "commercial": commercial}, weekly
