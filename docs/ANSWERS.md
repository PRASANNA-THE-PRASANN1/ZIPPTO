# Zippto Night Owl: answer table

## Q1. Delivered orders after cleaning (all 16 weeks)

**Answer:** delivered_orders=316981

Unit: orders. Definition: Delivered, deduplicated, non-test orders. File: `sql/questions/q01.sql`

```sql
SELECT count(*) AS delivered_orders FROM fact_orders;
```

## Q2. Net GMV by city since launch, ranked

**Answer:** rank=1, city=Bengaluru, net_gmv_inr=32123771.74; rank=2, city=Mumbai, net_gmv_inr=29164027.49; rank=3, city=Gurugram, net_gmv_inr=17017372.66; rank=4, city=Hyderabad, net_gmv_inr=16815852.52

Unit: INR. Definition: GMV minus refunds, refunds attributed to the parent order. File: `sql/questions/q02.sql`

```sql
SELECT rank() OVER (ORDER BY sum(gmv) - sum(refunds) DESC) AS rank, city,
       round(sum(gmv) - sum(refunds), 2) AS net_gmv_inr
FROM v_order_economics WHERE post_launch
GROUP BY city ORDER BY rank;
```

## Q3. Share of orders since launch that are night orders

**Answer:** night_order_share_pct=16.89

Unit: %. Definition: Night = 00:00-04:00 IST. File: `sql/questions/q03.sql`

```sql
SELECT round(100.0 * avg(is_night::INT), 2) AS night_order_share_pct
FROM fact_orders WHERE post_launch;
```

## Q4. Average order value of night and day orders since launch

**Answer:** period=night, aov_inr=475.08; period=day, aov_inr=575.3

Unit: INR. Definition: Mean GMV before discount. File: `sql/questions/q04.sql`

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(gmv), 2) AS aov_inr
FROM fact_orders WHERE post_launch GROUP BY ALL ORDER BY period DESC;
```

## Q5. On-time % for night and day orders since launch

**Answer:** period=night, on_time_pct=80.31; period=day, on_time_pct=66.58

Unit: %. Definition: delivered_minutes <= promised_minutes. File: `sql/questions/q05.sql`

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * avg((delivered_minutes <= promised_minutes)::INT), 2) AS on_time_pct
FROM fact_orders WHERE post_launch GROUP BY ALL ORDER BY period DESC;
```

## Q6. Contribution margin per order, night and day, since launch

**Answer:** period=night, cm_per_order_inr=-21.52; period=day, cm_per_order_inr=97.17

Unit: INR/order. Definition: Net revenue - rider - packaging - night store cost (all store-nights). File: `sql/questions/q06.sql`

```sql
-- Store cost comes from the store-night ledger, so nights without orders are included.
WITH variable AS (
  SELECT is_night, count(*) AS orders, sum(net_revenue - rider_cost - packaging_cost) AS variable_cm
  FROM v_order_economics WHERE post_launch GROUP BY is_night
),
store AS (SELECT sum(fixed_cost) AS night_cost FROM fact_store_night)
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round((variable_cm - CASE WHEN is_night THEN night_cost ELSE 0 END) / orders, 2) AS cm_per_order_inr
FROM variable CROSS JOIN store ORDER BY period DESC;
```

## Q7. City with the most negative contribution margin per night order

**Answer:** city=Hyderabad, night_cm_per_order_inr=-52.14

Unit: INR/order. Definition: As Q6, by city. File: `sql/questions/q07.sql`

```sql
WITH variable AS (
  SELECT city, count(*) AS orders, sum(net_revenue - rider_cost - packaging_cost) AS variable_cm
  FROM v_order_economics WHERE post_launch AND is_night GROUP BY city
),
store AS (SELECT city, sum(fixed_cost) AS night_cost FROM fact_store_night GROUP BY city)
SELECT city, round((variable_cm - night_cost) / orders, 2) AS night_cm_per_order_inr
FROM variable JOIN store USING (city) ORDER BY night_cm_per_order_inr LIMIT 1;
```

## Q8. Night repeat rate

**Answer:** night_repeat_rate_pct=85.72

Unit: %. Definition: Night customers since launch with 2 or more night orders. File: `sql/questions/q08.sql`

```sql
WITH per_customer AS (
  SELECT customer_id, count(*) AS n FROM fact_orders WHERE post_launch AND is_night GROUP BY customer_id
)
SELECT round(100.0 * avg((n >= 2)::INT), 2) AS night_repeat_rate_pct FROM per_customer;
```

## Q9. Refund rate for night and day orders since launch

**Answer:** period=night, refund_rate_pct=2.72; period=day, refund_rate_pct=1.81

Unit: %. Definition: Refunded GMV / delivered GMV. File: `sql/questions/q09.sql`

```sql
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * sum(refunds) / sum(gmv), 2) AS refund_rate_pct
FROM v_order_economics WHERE post_launch GROUP BY ALL ORDER BY period DESC;
```

## Q10. Duplicate order rows removed

**Answer:** duplicate_rows_removed=3702

Unit: rows. Definition: Exact copies plus app/legacy_pos double logging. File: `sql/questions/q10.sql`

```sql
-- One order_id per real order: covers exact copies and app/legacy_pos double logging.
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows_removed FROM raw_orders;
```

## Q11. Raw rows with UTC timestamps

**Answer:** utc_rows=102224

Unit: rows. Definition: created_at ending in Z, before cleaning. File: `sql/questions/q11.sql`

```sql
SELECT count(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';
```

## Q12. Night orders per assigned user by group, and lift

**Answer:** experiment_group=free_delivery, assigned_users=21098, night_orders_per_user=0.7467, lift_pct=14.85; experiment_group=control, assigned_users=20902, night_orders_per_user=0.6501, lift_pct=14.85

Unit: orders/user; %. Definition: All assigned customers, since launch. File: `sql/questions/q12.sql`

```sql
-- Intention-to-treat: every assigned customer is in the denominator.
WITH night AS (
  SELECT customer_id, count(*) AS n FROM fact_orders WHERE post_launch AND is_night GROUP BY customer_id
),
grp AS (
  SELECT experiment_group, count(*) AS assigned_users, sum(coalesce(n, 0)) / count(*) AS per_user
  FROM dim_experiment LEFT JOIN night USING (customer_id) GROUP BY experiment_group
)
SELECT experiment_group, assigned_users, round(per_user, 4) AS night_orders_per_user,
       round(100.0 * (max(per_user) FILTER (WHERE experiment_group = 'free_delivery') OVER ()
             / max(per_user) FILTER (WHERE experiment_group = 'control') OVER () - 1), 2) AS lift_pct
FROM grp ORDER BY experiment_group DESC;
```
