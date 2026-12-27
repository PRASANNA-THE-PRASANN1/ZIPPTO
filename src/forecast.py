"""28-day night demand forecast by city, chosen by rolling-origin backtest."""
import warnings

import duckdb
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from statsmodels.tsa.holtwinters import ExponentialSmoothing

HORIZON, TEST_DAYS, ORIGINS, Z80 = 28, 14, (28, 35, 42), 1.2816


def daily_demand(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Date x city night orders since launch, with genuine zeros."""
    rows = con.execute("""SELECT order_date, city, sum(orders) AS orders FROM v_ledger
                          WHERE post_launch AND is_night GROUP BY ALL""").df()
    wide = rows.pivot(index="order_date", columns="city", values="orders")
    return wide.reindex(pd.date_range(wide.index.min(), wide.index.max()), fill_value=0).fillna(0)


def seasonal_naive(y: pd.Series, h: int) -> np.ndarray:
    return np.resize(y.to_numpy()[-7:], h)


def calendar_ridge(y: pd.Series, h: int) -> np.ndarray:
    """Weekday effects plus a penalised linear trend."""
    dates = y.index.append(pd.date_range(y.index[-1] + pd.Timedelta(days=1), periods=h))
    x = np.column_stack([np.eye(7)[dates.dayofweek], np.arange(len(dates)) / 7])
    return Ridge(alpha=1.0).fit(x[:len(y)], y).predict(x[len(y):])


def holt_winters(y: pd.Series, h: int) -> np.ndarray:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(y.to_numpy(float), trend="add", damped_trend=True,
                                   seasonal="add", seasonal_periods=7,
                                   initialization_method="estimated").fit()
    return fit.forecast(h)


MODELS = {"seasonal_naive": seasonal_naive, "calendar_ridge": calendar_ridge,
          "holt_winters": holt_winters}  # ordered simplest first


def predict(model: str, y: pd.Series, h: int) -> np.ndarray:
    return np.clip(MODELS[model](y, h), 0, None)


def backtest(demand: pd.DataFrame) -> pd.DataFrame:
    """Each fold trains only on days before its origin."""
    parts = [pd.DataFrame({"model": m, "origin": o, "city": city, "date": demand.index[o:o + TEST_DAYS],
                           "actual": demand[city].iloc[o:o + TEST_DAYS].to_numpy(),
                           "forecast": predict(m, demand[city].iloc[:o], TEST_DAYS)})
             for m in MODELS for o in ORIGINS for city in demand.columns]
    return pd.concat(parts, ignore_index=True)


def scores(results: pd.DataFrame) -> pd.DataFrame:
    e = results.assign(error=results.forecast - results.actual)
    out = e.groupby("model").apply(lambda g: pd.Series({
        "mae": g.error.abs().mean(), "rmse": np.sqrt((g.error ** 2).mean()),
        "wape_pct": 100 * g.error.abs().sum() / g.actual.sum(),
        "bias_pct": 100 * g.error.sum() / g.actual.sum()}), include_groups=False)
    return out.reindex(list(MODELS)).reset_index()


def choose(table: pd.DataFrame, tolerance: float = 1.05) -> str:
    """Simplest model within 5% of the best WAPE."""
    return table[table.wape_pct <= table.wape_pct.min() * tolerance].model.iloc[0]


def forecast(demand: pd.DataFrame, results: pd.DataFrame, model: str) -> pd.DataFrame:
    """City and company forecasts with approximate 80% intervals from backtest errors."""
    dates = pd.date_range(demand.index[-1] + pd.Timedelta(days=1), periods=HORIZON)
    errors = results[results.model == model].assign(error=lambda d: d.actual - d.forecast)
    points = {city: predict(model, demand[city], HORIZON) for city in demand.columns}
    points["All cities"] = sum(points.values())
    frames = []
    for city, value in points.items():
        e = errors if city == "All cities" else errors[errors.city == city]
        daily = e.groupby(["origin", "date"]).error.sum()
        spread = Z80 * np.sqrt((daily ** 2).mean())
        frames.append(pd.DataFrame({"date": dates, "city": city, "orders": value,
                                    "low": np.clip(value - spread, 0, None), "high": value + spread}))
    return pd.concat(frames, ignore_index=True)


def weekly(daily: pd.DataFrame) -> pd.DataFrame:
    """Weekly points; interval half-width grows with sqrt(days), assuming independent errors."""
    d = daily.assign(week=(daily.date - daily.date.min()).dt.days // 7 + 1, half=(daily.high - daily.orders) ** 2)
    out = d.groupby(["city", "week"], as_index=False)[["orders", "half"]].sum()
    out["low"] = np.clip(out.orders - np.sqrt(out.half), 0, None)
    out["high"] = out.orders + np.sqrt(out.half)
    return out.drop(columns="half")


def scenarios(con: duckdb.DuckDBPyConnection, daily: pd.DataFrame) -> pd.DataFrame:
    """28-day night contribution after store cost. Margin per order is from the last 28 days."""
    base = """FROM v_order_economics WHERE is_night AND post_launch
              AND order_date > (SELECT max(order_date) - INTERVAL 28 DAY FROM fact_orders)"""
    margin = "avg(net_revenue - rider_cost - packaging_cost)"
    mix = con.execute(f"SELECT city, {margin} AS cm {base} GROUP BY city").df().set_index("city").cm
    paid = con.execute(f"""SELECT city, {margin} AS cm {base} AND experiment_group = 'control'
                           GROUP BY city""").df().set_index("city").cm
    cost = con.execute("""SELECT f.city, count(DISTINCT store_id) * max(p.night_cost) AS per_night
                          FROM fact_store_night f, cost_params p GROUP BY f.city""").df().set_index("city").per_night
    totals = daily[daily.city != "All cities"].groupby("city")[["orders", "low", "high"]].sum()
    cases = {"current_low": (totals.low, mix), "current_base": (totals.orders, mix),
             "current_high": (totals.high, mix), "fee_restored_same_demand": (totals.orders, paid),
             "fee_restored_13pct_less_demand": (totals.orders * 0.87, paid)}
    return pd.concat([pd.DataFrame({
        "scenario": name, "city": totals.index, "orders": orders.to_numpy(),
        "cm_per_order_before_store_cost": cm.reindex(totals.index).to_numpy(),
        "store_cost": cost.reindex(totals.index).to_numpy() * HORIZON,
    }) for name, (orders, cm) in cases.items()]).assign(
        contribution=lambda d: d.orders * d.cm_per_order_before_store_cost - d.store_cost)


def run(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    demand = daily_demand(con)
    results = backtest(demand)
    table = scores(results)
    model = choose(table)
    daily = forecast(demand, results, model)
    table["selected"] = table.model == model
    return {"forecast": daily, "forecast_weekly": weekly(daily), "model_comparison": table,
            "backtest": results, "scenarios": scenarios(con, daily)}
