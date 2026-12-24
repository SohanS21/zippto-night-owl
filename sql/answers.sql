-- Q1
SELECT COUNT(*) AS delivered_orders FROM clean_orders;
-- Q2
SELECT city, ROUND(SUM(net_gmv),2) AS net_gmv_inr
FROM order_fact WHERE since_launch=1 GROUP BY city ORDER BY net_gmv_inr DESC;
-- Q3
SELECT ROUND(100.0*SUM(period='Night')/COUNT(*),4) AS night_share_pct
FROM order_fact WHERE since_launch=1;
-- Q4
SELECT period, ROUND(AVG(gmv),2) AS aov_inr
FROM order_fact WHERE since_launch=1 GROUP BY period ORDER BY period;
-- Q5
SELECT period, ROUND(100.0*AVG(on_time),4) AS on_time_pct
FROM order_fact WHERE since_launch=1 GROUP BY period ORDER BY period;
-- Q6
WITH p AS (
 SELECT period,COUNT(*) AS orders,SUM(net_revenue-rider_cost-packaging_cost) AS before_store
 FROM order_fact WHERE since_launch=1 GROUP BY period
)
SELECT period, ROUND((before_store-CASE WHEN period='Night'
 THEN (SELECT SUM(cost) FROM store_nights) ELSE 0 END)/orders,2) AS cm_per_order_inr
FROM p ORDER BY period;
-- Q7
SELECT o.city, ROUND((SUM(o.net_revenue-o.rider_cost-o.packaging_cost)-
 (SELECT SUM(s.cost) FROM store_nights s WHERE s.city=o.city))/COUNT(*),2) AS night_cm_per_order_inr
FROM order_fact o WHERE o.since_launch=1 AND o.period='Night'
GROUP BY o.city ORDER BY night_cm_per_order_inr ASC;
-- Q8
WITH users AS (
 SELECT customer_id,COUNT(*) AS n FROM order_fact
 WHERE since_launch=1 AND period='Night' GROUP BY customer_id
)
SELECT COUNT(*) AS night_users,SUM(n>=2) AS repeat_users,
 ROUND(100.0*SUM(n>=2)/COUNT(*),4) AS repeat_pct FROM users;
-- Q9
SELECT period,ROUND(100.0*SUM(refund_gmv)/SUM(gmv),4) AS refund_pct
FROM order_fact WHERE since_launch=1 GROUP BY period ORDER BY period;
-- Q10
SELECT COUNT(*)-COUNT(DISTINCT order_id) AS duplicate_rows_removed FROM raw_orders;
-- Q11
SELECT COUNT(*) AS raw_utc_rows FROM raw_orders WHERE substr(created_at,-1)='Z';
-- Q12
WITH u AS (
 SELECT a.customer_id,a.experiment_group,COUNT(o.order_id) AS n
 FROM assignments a LEFT JOIN order_fact o ON o.customer_id=a.customer_id
   AND o.since_launch=1 AND o.period='Night'
 GROUP BY a.customer_id,a.experiment_group
), g AS (
 SELECT experiment_group,COUNT(*) AS assigned_users,SUM(n) AS night_orders,
 AVG(1.0*n) AS orders_per_user FROM u GROUP BY experiment_group
)
SELECT *,ROUND(100.0*((SELECT orders_per_user FROM g WHERE experiment_group='free_delivery')/
 (SELECT orders_per_user FROM g WHERE experiment_group='control')-1),4) AS lift_pct
FROM g ORDER BY experiment_group;
