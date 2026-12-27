SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(gmv), 2) AS aov_inr
FROM fact_orders WHERE post_launch GROUP BY ALL ORDER BY period DESC;
