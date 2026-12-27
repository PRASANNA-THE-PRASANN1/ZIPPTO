-- One row per eligible night-enabled store and post-launch night.
CREATE OR REPLACE TABLE fact_store_night AS
SELECT s.store_id, s.city, d.night_date::DATE AS order_date, p.night_cost AS fixed_cost
FROM dim_stores s
CROSS JOIN cost_params p
CROSS JOIN (
  SELECT unnest(generate_series(p.launch::DATE, (SELECT max(order_date)::DATE FROM fact_orders), INTERVAL 1 DAY)) AS night_date
  FROM cost_params p
) d
WHERE s.night_enabled;

CREATE OR REPLACE VIEW v_order_economics AS
WITH refunds AS (
  SELECT parent_order_id, sum(refund_amount) AS refund_amount FROM fact_refunds GROUP BY 1
),
night_volume AS (
  SELECT store_id, order_date, count(*) AS n FROM fact_orders WHERE is_night GROUP BY ALL
)
SELECT o.order_id, o.customer_id, o.store_id, o.city, o.order_date::DATE AS order_date,
  o.week_start::DATE AS week_start, o.hour, o.hour_band, o.is_night, o.post_launch, e.experiment_group,
  1 AS orders, o.gmv, coalesce(r.refund_amount, 0) AS refunds, o.discount, o.delivery_fee,
  p.margin * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
  c.rider_cost_per_order AS rider_cost, p.packaging AS packaging_cost,
  coalesce(f.fixed_cost / v.n, 0) AS fixed_cost,
  (o.delivered_minutes <= o.promised_minutes)::INT AS on_time
FROM fact_orders o
CROSS JOIN cost_params p
JOIN dim_hourly_cost c ON c.hour = o.hour
LEFT JOIN refunds r ON r.parent_order_id = o.order_id
LEFT JOIN dim_experiment e USING (customer_id)
LEFT JOIN fact_store_night f ON o.is_night AND f.store_id = o.store_id AND f.order_date = o.order_date::DATE
LEFT JOIN night_volume v ON o.is_night AND v.store_id = o.store_id AND v.order_date = o.order_date;

-- Orders plus zero-order store-nights. Their NULL hour/group drop out of subgroup filters.
CREATE OR REPLACE VIEW v_ledger AS
SELECT * FROM v_order_economics
UNION ALL BY NAME
SELECT f.store_id, f.city, f.order_date, date_trunc('week', f.order_date)::DATE AS week_start,
  'night' AS hour_band, TRUE AS is_night, TRUE AS post_launch,
  0 AS orders, 0 AS gmv, 0 AS refunds, 0 AS discount, 0 AS delivery_fee, 0 AS net_revenue,
  0 AS rider_cost, 0 AS packaging_cost, f.fixed_cost
FROM fact_store_night f
ANTI JOIN (SELECT DISTINCT store_id, order_date FROM v_order_economics WHERE is_night) o
  USING (store_id, order_date);
