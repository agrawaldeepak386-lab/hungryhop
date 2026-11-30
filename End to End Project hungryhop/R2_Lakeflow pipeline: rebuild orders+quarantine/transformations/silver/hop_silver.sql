CREATE OR REFRESH MATERIALIZED VIEW order_events_dedup
COMMENT 'One row per event_id: keeps the first occurrence of every event (earliest source file) with all bronze columns.'
AS

SELECT *
FROM IDENTIFIER(:catalog || '.bronze.order_events')
WHERE cast(event_ts AS DATE) <= DATE'2026-08-31'
QUALIFY row_number() OVER (PARTITION BY event_id ORDER BY _source_file, _ingest_ts) = 1;


CREATE TEMPORARY VIEW restaurants_current
COMMENT 'Current state of the restaurant feed: latest CDC record per restaurant_id, deleted restaurants excluded.'
AS
SELECT * EXCEPT (_rn)
FROM (
  SELECT
    *,
    row_number() OVER (PARTITION BY restaurant_id ORDER BY cast(op_ts AS TIMESTAMP) DESC) AS _rn
  FROM read_files('/Volumes/' || :catalog || '/raw/landing/restaurants_cdc', format => 'json')
)
WHERE _rn = 1
  AND op != 'DELETE';


CREATE TEMPORARY VIEW order_facts
COMMENT 'One row per order from order_events_dedup: event timestamps and attributes, plus the quarantine rule flags Q-A..Q-D and the failed_rules array.'
AS
WITH agg AS (
  SELECT
    order_id,
    min(CASE WHEN event_type = 'placed'    THEN cast(event_ts AS TIMESTAMP) END) AS placed_ts,
    min(CASE WHEN event_type = 'accepted'  THEN cast(event_ts AS TIMESTAMP) END) AS accepted_ts,
    min(CASE WHEN event_type = 'picked_up' THEN cast(event_ts AS TIMESTAMP) END) AS picked_up_ts,
    min(CASE WHEN event_type = 'delivered' THEN cast(event_ts AS TIMESTAMP) END) AS delivered_ts,
    min(CASE WHEN event_type = 'cancelled' THEN cast(event_ts AS TIMESTAMP) END) AS cancelled_ts,
    max(CASE WHEN event_type = 'placed' THEN customer_id      END) AS customer_id,
    max(CASE WHEN event_type = 'placed' THEN restaurant_id    END) AS restaurant_id,
    max(CASE WHEN event_type = 'placed' THEN zone_id          END) AS zone_id,
    max(CASE WHEN event_type = 'placed' THEN delivery_class   END) AS delivery_class,
    max(CASE WHEN event_type = 'placed' THEN promised_minutes END) AS promised_minutes,
    max(CASE WHEN event_type = 'placed' THEN order_value      END) AS order_value,
    max(CASE WHEN event_type = 'placed' THEN platform         END) AS platform,
    coalesce(
      max(CASE WHEN event_type = 'picked_up' THEN rider_id END),
      max(CASE WHEN event_type = 'delivered' THEN rider_id END)
    ) AS rider_id,
    max(CASE WHEN event_type = 'cancelled' THEN cancelled_by END) AS cancelled_by,
    sum(CASE WHEN event_type = 'delivered' THEN 1 ELSE 0 END) AS n_delivered,
    sum(CASE WHEN event_type = 'cancelled' THEN 1 ELSE 0 END) AS n_cancelled
  FROM order_events_dedup
  GROUP BY order_id
),
flagged AS (
  SELECT
    a.*,
    c.customer_id IS NULL
      OR r.restaurant_id IS NULL
      OR z.zone_id IS NULL
      OR (a.rider_id IS NOT NULL AND rd.rider_id IS NULL) AS fails_qa,

    a.n_delivered + a.n_cancelled != 1 AS fails_qb,
 
    a.accepted_ts < a.placed_ts
      OR a.picked_up_ts < a.accepted_ts
      OR a.delivered_ts < a.picked_up_ts AS fails_qc,
   
    a.order_value <= 0
      OR NOT coalesce(a.delivery_class IN ('instant', 'standard'), false)
      OR (a.delivery_class = 'instant'
          AND coalesce(a.promised_minutes != 10, true))
      OR (a.delivery_class = 'standard'
          AND NOT coalesce(a.promised_minutes IN (30, 35, 40, 45), false)) AS fails_qd
  FROM agg a
  LEFT JOIN IDENTIFIER(:catalog || '.raw.customers') c   ON a.customer_id = c.customer_id
  LEFT JOIN restaurants_current r                        ON a.restaurant_id = r.restaurant_id
  LEFT JOIN IDENTIFIER(:catalog || '.raw.zones') z       ON a.zone_id = z.zone_id
  LEFT JOIN IDENTIFIER(:catalog || '.raw.riders') rd     ON a.rider_id = rd.rider_id
)
SELECT
  order_id,
  CASE WHEN n_delivered >= 1 THEN 'delivered' ELSE 'cancelled' END AS status,
  customer_id,
  restaurant_id,
  zone_id,
  delivery_class,
  promised_minutes,
  order_value,
  platform,
  rider_id,
  cancelled_by,
  placed_ts,
  accepted_ts,
  picked_up_ts,
  delivered_ts,
  cancelled_ts,
  array_compact(array(
    CASE WHEN fails_qa THEN 'Q-A' END,
    CASE WHEN fails_qb THEN 'Q-B' END,
    CASE WHEN fails_qc THEN 'Q-C' END,
    CASE WHEN fails_qd THEN 'Q-D' END
  )) AS failed_rules
FROM flagged;


CREATE OR REFRESH MATERIALIZED VIEW orders
COMMENT 'One row per clean order: breaks no quarantine rule (Q-A..Q-D).'
AS
SELECT
  order_id,
  status,
  customer_id,
  restaurant_id,
  zone_id,
  delivery_class,
  cast(promised_minutes AS INT) AS promised_minutes,
  cast(order_value AS DOUBLE)   AS order_value,
  platform,
  rider_id,
  cancelled_by,
  placed_ts,
  accepted_ts,
  picked_up_ts,
  delivered_ts,
  cancelled_ts
FROM order_facts
WHERE size(failed_rules) = 0;


CREATE OR REFRESH MATERIALIZED VIEW orders_quarantine
COMMENT 'Orders that break at least one quarantine rule, with every failed rule id (Q-A, Q-B, Q-C, Q-D).'
AS
SELECT
  order_id,
  failed_rules
FROM order_facts
WHERE size(failed_rules) > 0;
