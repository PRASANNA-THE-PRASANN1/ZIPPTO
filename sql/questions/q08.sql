WITH per_customer AS (
  SELECT customer_id, count(*) AS n FROM fact_orders WHERE post_launch AND is_night GROUP BY customer_id
)
SELECT round(100.0 * avg((n >= 2)::INT), 2) AS night_repeat_rate_pct FROM per_customer;
