-- Store cost comes from the store-night ledger, so nights without orders are included.
WITH variable AS (
  SELECT is_night, count(*) AS orders, sum(net_revenue - rider_cost - packaging_cost) AS variable_cm
  FROM v_order_economics WHERE post_launch GROUP BY is_night
),
store AS (SELECT sum(fixed_cost) AS night_cost FROM fact_store_night)
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round((variable_cm - CASE WHEN is_night THEN night_cost ELSE 0 END) / orders, 2) AS cm_per_order_inr
FROM variable CROSS JOIN store ORDER BY period DESC;
