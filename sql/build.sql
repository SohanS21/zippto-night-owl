-- Input tables raw_orders, stores, assignments, rider_costs and settings are loaded by pipeline.py.
DROP TABLE IF EXISTS dedup_orders;
CREATE TABLE dedup_orders AS
WITH ranked AS (
  SELECT *, ROW_NUMBER() OVER (
    PARTITION BY order_id ORDER BY CASE WHEN source_system='app' THEN 0 ELSE 1 END, rowid
  ) AS rn FROM raw_orders
)
SELECT * FROM ranked WHERE rn=1;
CREATE UNIQUE INDEX dedup_key ON dedup_orders(order_id);
DROP TABLE IF EXISTS refunds;
CREATE TABLE refunds AS
  SELECT substr(order_id,1,length(order_id)-2) AS parent_id, -SUM(gmv) AS refund_gmv
  FROM dedup_orders WHERE status='REFUNDED' AND is_test='False'
    AND substr(order_id,-2)='-R' GROUP BY 1;
CREATE UNIQUE INDEX refund_parent ON refunds(parent_id);
DROP TABLE IF EXISTS clean_orders;
CREATE TABLE clean_orders AS
WITH delivered AS (
  SELECT r.*, datetime(replace(substr(r.created_at,1,19),'T',' '),
    CASE WHEN substr(r.created_at,-1)='Z' THEN '+330 minutes' ELSE '+0 minutes' END) AS created_ist
  FROM dedup_orders r WHERE status='DELIVERED' AND is_test='False'
), base AS (
  SELECT d.order_id,d.customer_id,d.store_id,d.rider_id,s.city,d.created_ist,
    date(d.created_ist) AS order_date, CAST(strftime('%H',d.created_ist) AS INTEGER) AS hour,
    CASE WHEN d.created_ist >= '2026-09-28 00:00:00' THEN 1 ELSE 0 END AS since_launch,
    CASE WHEN CAST(strftime('%H',d.created_ist) AS INTEGER)<4 THEN 'Night' ELSE 'Day' END AS period,
    CASE WHEN CAST(strftime('%H',d.created_ist) AS INTEGER)<4 THEN '00–03 Night'
      WHEN CAST(strftime('%H',d.created_ist) AS INTEGER)<8 THEN '04–07 Early'
      WHEN CAST(strftime('%H',d.created_ist) AS INTEGER)<12 THEN '08–11 Morning'
      WHEN CAST(strftime('%H',d.created_ist) AS INTEGER)<18 THEN '12–17 Afternoon'
      ELSE '18–23 Evening' END AS hour_band,
    CASE WHEN d.created_ist >= '2026-09-28 00:00:00'
      THEN 1+CAST((julianday(date(d.created_ist))-julianday('2026-09-28'))/7 AS INTEGER) END AS launch_week,
    d.gmv,d.discount,d.delivery_fee,COALESCE(f.refund_gmv,0) AS refund_gmv,
    d.promised_minutes,d.delivered_minutes,
    CASE WHEN d.delivered_minutes<=d.promised_minutes THEN 1 ELSE 0 END AS on_time,
    COALESCE(a.experiment_group,'Unassigned') AS experiment_group
  FROM delivered d JOIN stores s ON s.store_id=d.store_id
  LEFT JOIN refunds f ON f.parent_id=d.order_id
  LEFT JOIN assignments a ON a.customer_id=d.customer_id
)
SELECT * FROM base;
CREATE UNIQUE INDEX IF NOT EXISTS clean_order_id ON clean_orders(order_id);
CREATE INDEX IF NOT EXISTS clean_date ON clean_orders(order_date,period);
CREATE INDEX IF NOT EXISTS clean_store_date ON clean_orders(store_id,order_date,period);

DROP TABLE IF EXISTS store_nights;
CREATE TABLE store_nights AS
WITH RECURSIVE dates(d) AS (
  SELECT date('2026-09-28')
  UNION ALL SELECT date(d,'+1 day') FROM dates
  WHERE d < (SELECT max(order_date) FROM clean_orders)
)
SELECT s.store_id,s.city,d AS order_date,
  (SELECT value FROM settings WHERE key='night_store_cost_per_store_per_night_inr') AS cost,
  COUNT(o.order_id) AS night_orders
FROM stores s CROSS JOIN dates
LEFT JOIN clean_orders o ON o.store_id=s.store_id AND o.order_date=d
  AND o.period='Night' AND o.since_launch=1
WHERE s.night_enabled='True' GROUP BY s.store_id,s.city,d;
CREATE UNIQUE INDEX IF NOT EXISTS store_night_key ON store_nights(store_id,order_date);

DROP TABLE IF EXISTS order_fact;
CREATE TABLE order_fact AS
WITH city_night AS (
  SELECT city,order_date,SUM(cost) AS total_cost,SUM(night_orders) AS total_orders,
    SUM(CASE WHEN night_orders=0 THEN cost ELSE 0 END) AS idle_cost
  FROM store_nights GROUP BY city,order_date
), economics AS (
  SELECT o.*,o.gmv-o.refund_gmv AS net_gmv,
    (o.gmv-o.refund_gmv-o.discount)*(SELECT value FROM settings WHERE key='gross_margin_on_goods')
      +o.delivery_fee AS net_revenue,
    h.rider_cost_per_order AS rider_cost,
    (SELECT value FROM settings WHERE key='packaging_cost_per_order') AS packaging_cost,
    CASE WHEN o.since_launch=1 AND o.period='Night' THEN
      COALESCE(sn.cost/NULLIF(sn.night_orders,0),0)
      +COALESCE(cn.idle_cost/NULLIF(cn.total_orders,0),0)
      ELSE 0 END AS store_cost
  FROM clean_orders o JOIN rider_costs h ON h.hour=o.hour
  LEFT JOIN store_nights sn ON sn.store_id=o.store_id AND sn.order_date=o.order_date
  LEFT JOIN city_night cn ON cn.city=o.city AND cn.order_date=o.order_date
)
SELECT *,net_revenue-rider_cost-packaging_cost-store_cost AS contribution_margin
FROM economics;
CREATE UNIQUE INDEX IF NOT EXISTS fact_order_id ON order_fact(order_id);
CREATE INDEX IF NOT EXISTS fact_filters ON order_fact(since_launch,city,launch_week,period,experiment_group);
CREATE INDEX IF NOT EXISTS fact_customer ON order_fact(customer_id,since_launch,period);

-- A city-date with no night orders cannot allocate its cost to orders.
-- Retain these costs for reporting even when there is no matching order.
DROP VIEW IF EXISTS unallocated_store_cost;
CREATE VIEW unallocated_store_cost AS
SELECT city,order_date,SUM(cost) AS cost FROM store_nights
GROUP BY city,order_date HAVING SUM(night_orders)=0;
