SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * sum(refunds) / sum(gmv), 2) AS refund_rate_pct
FROM v_order_economics WHERE post_launch GROUP BY ALL ORDER BY period DESC;
