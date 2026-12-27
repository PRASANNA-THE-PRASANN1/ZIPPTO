SELECT round(100.0 * avg(is_night::INT), 2) AS night_order_share_pct
FROM fact_orders WHERE post_launch;
