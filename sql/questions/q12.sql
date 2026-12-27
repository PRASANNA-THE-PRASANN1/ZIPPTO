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
