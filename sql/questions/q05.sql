SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * avg((delivered_minutes <= promised_minutes)::INT), 2) AS on_time_pct
FROM fact_orders WHERE post_launch GROUP BY ALL ORDER BY period DESC;
