WITH variable AS (
  SELECT city, count(*) AS orders, sum(net_revenue - rider_cost - packaging_cost) AS variable_cm
  FROM v_order_economics WHERE post_launch AND is_night GROUP BY city
),
store AS (SELECT city, sum(fixed_cost) AS night_cost FROM fact_store_night GROUP BY city)
SELECT city, round((variable_cm - night_cost) / orders, 2) AS night_cm_per_order_inr
FROM variable JOIN store USING (city) ORDER BY night_cm_per_order_inr LIMIT 1;
