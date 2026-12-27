"""Single metric layer used by reports, dashboard and assistant."""
import math

import duckdb
import pandas as pd

DIMENSIONS = {"city", "store_id", "order_date", "week_start", "hour", "hour_band",
              "is_night", "post_launch", "experiment_group"}


def build_sql(group_by: list[str] | None = None, filters: dict | None = None) -> tuple[str, list]:
    """Parameterised KPI query. Filter values may be scalars or lists."""
    group_by, filters = group_by or [], filters or {}
    unknown = (set(group_by) | set(filters)) - DIMENSIONS
    if unknown:
        raise ValueError(f"Unknown dimensions: {sorted(unknown)}")
    clauses, params = ["TRUE"], []
    for col, value in filters.items():
        values = list(value) if isinstance(value, (list, tuple)) else [value]
        if not values:
            clauses.append("FALSE")
            continue
        clauses.append(f"{col} IN ({','.join('?' * len(values))})")
        params += values
    where = " AND ".join(clauses)
    dims = "".join(f"{c}, " for c in group_by)
    join = f"USING ({', '.join(group_by)})" if group_by else "ON TRUE"
    group = f"GROUP BY {', '.join(group_by)}" if group_by else ""
    sql = f"""
    WITH rows AS (SELECT * FROM v_ledger WHERE {where}),
    totals AS (
      SELECT {dims}
        coalesce(sum(orders), 0) AS orders, sum(gmv) AS gross_gmv, sum(refunds) AS refunds,
        sum(gmv) - sum(refunds) AS net_gmv, sum(discount) AS discounts,
        sum(delivery_fee) AS delivery_fees, sum(net_revenue) AS net_revenue,
        sum(rider_cost) AS rider_cost, sum(packaging_cost) AS packaging_cost,
        sum(net_revenue - rider_cost - packaging_cost) AS variable_cm,
        sum(fixed_cost) AS fixed_cost,
        sum(net_revenue - rider_cost - packaging_cost - fixed_cost) AS full_cm,
        100.0 * avg(on_time) AS on_time_pct
      FROM rows {group}
    ),
    per_customer AS (
      SELECT {dims} customer_id, count(*) AS n FROM rows WHERE orders = 1 GROUP BY ALL
    ),
    repeaters AS (
      SELECT {dims} count(*) AS customers, 100.0 * avg((n >= 2)::INT) AS repeat_rate_pct
      FROM per_customer {group}
    )
    SELECT totals.*, customers, repeat_rate_pct,
      gross_gmv / nullif(orders, 0) AS aov,
      100.0 * refunds / nullif(gross_gmv, 0) AS refund_rate_pct,
      variable_cm / nullif(orders, 0) AS variable_cm_per_order,
      full_cm / nullif(orders, 0) AS cm_per_order,
      (full_cm - refunds) / nullif(orders, 0) AS refund_adjusted_cm_per_order
    FROM totals LEFT JOIN repeaters {join}
    {'ORDER BY ' + ', '.join(group_by) if group_by else ''}
    """
    return sql, params


def kpis(con: duckdb.DuckDBPyConnection, group_by: list[str] | None = None,
         filters: dict | None = None) -> pd.DataFrame:
    """Aggregate KPIs."""
    return con.execute(*build_sql(group_by, filters)).df()


def break_even_orders(fixed_cost: float, variable_cm_per_order: float) -> int | None:
    """Orders per store-night needed; None if volume alone can never break even."""
    if not variable_cm_per_order or variable_cm_per_order <= 0 or math.isnan(variable_cm_per_order):
        return None
    return math.ceil(fixed_cost / variable_cm_per_order)
