SELECT rank() OVER (ORDER BY sum(gmv) - sum(refunds) DESC) AS rank, city,
       round(sum(gmv) - sum(refunds), 2) AS net_gmv_inr
FROM v_order_economics WHERE post_launch
GROUP BY city ORDER BY rank;
