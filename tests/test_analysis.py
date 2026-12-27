import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import customers, experiment, forecast  # noqa: E402
from tests.test_data import small_warehouse  # noqa: E402


def sample(n=400):
    rng = np.random.default_rng(1)
    orders = rng.poisson(1, n)
    return pd.DataFrame({"experiment_group": [experiment.T, experiment.C] * (n // 2),
                         "night_orders": orders, "night_gmv": orders * 100.0})


def test_zero_order_customers_stay_in_denominator():
    con = small_warehouse()
    con.execute("CREATE OR REPLACE TABLE dim_experiment AS SELECT * FROM (VALUES "
                "('C1','control'), ('C9','free_delivery')) t(customer_id, experiment_group)")
    con.execute("CREATE TABLE dim_customers AS SELECT * FROM (VALUES "
                "('C1','Mumbai','2026-01-01'), ('C9','Mumbai','2026-01-01')) t(customer_id, city, signup_date)")
    df = experiment.customer_table(con).set_index("customer_id")
    assert len(df) == 2 and df.night_orders.to_dict() == {"C1": 2, "C9": 0}


def test_bootstrap_reproducible_and_constant_ratio():
    a = experiment.ratio_effect(sample(), "night_gmv", "night_orders", reps=200)
    assert a == experiment.ratio_effect(sample(), "night_gmv", "night_orders", reps=200)
    assert a["diff"] == 0 and a["p"] == 1


def test_mean_effect():
    out = experiment.mean_effect(pd.Series([2, 4, 6]), pd.Series([1, 2, 3]))
    assert out["diff"] == 2 and out["lift_pct"] == 100
    assert out["ci_low"] < 2 < out["ci_high"]


def test_segments_cover_every_customer_once():
    con = small_warehouse()
    con.execute("CREATE TABLE dim_customers AS SELECT * FROM (VALUES "
                "('C1','2026-01-01'), ('C2','2026-01-01'), ('C9','2026-01-01')) t(customer_id, signup_date)")
    df = customers.behaviour_table(con).set_index("customer_id")
    assert df.segment.to_dict() == {"C1": "night_only", "C2": "day_only", "C9": "inactive"}
    assert customers.segments(df).customers.sum() == 3


def test_cohort_excludes_incomplete_follow_up():
    con = small_warehouse()  # data ends 29 Sep
    assert customers.cohorts(con, (14,)).empty
    out = customers.cohorts(con, (1,))
    assert (out.customers.sum(), out.repeat_pct.iat[0]) == (1, 100)


def demand_fixture():
    idx = pd.date_range("2026-09-28", periods=56)
    rng = np.random.default_rng(0)
    return pd.DataFrame({c: rng.poisson(20, 56) for c in ("A", "B")}, index=idx)


def test_backtest_has_no_future_leakage():
    base = demand_fixture()
    changed = base.copy()
    changed.iloc[42:] *= 10
    a, b = forecast.backtest(base), forecast.backtest(changed)
    np.testing.assert_allclose(a.forecast, b.forecast)


def test_forecast_non_negative_and_coherent():
    demand = demand_fixture()
    out = forecast.forecast(demand, forecast.backtest(demand), "holt_winters")
    assert (out[["orders", "low"]] >= 0).all().all()
    cities = out[out.city != "All cities"].groupby("date").orders.sum()
    np.testing.assert_allclose(cities, out[out.city == "All cities"].set_index("date").orders)


def test_simplest_model_wins_near_ties():
    table = pd.DataFrame({"model": list(forecast.MODELS), "wape_pct": [10.4, 10.0, 10.0]})
    assert forecast.choose(table) == "seasonal_naive"
