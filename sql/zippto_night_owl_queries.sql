-- =============================================================================
-- Zippto Night Owl — Canonical Cleaning Pipeline & All 12 Business Questions
-- Dialect: DuckDB SQL (ANSI-compatible CTEs)
-- Dataset: zippto_night_owl_v1.1 (16 weeks: 2026-08-03 to 2026-11-22 IST)
-- Launch cutoff: 2026-09-28 00:00:00 IST (Weeks 9–16 = 56 nights)
-- Night window: 00:00:00 to 03:59:59 IST (EXTRACT(hour FROM created_at_ist) < 4)
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 0. LOAD RAW TABLES (paths relative to project root)
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv('data/raw/orders.csv', header=true, all_varchar=true, nullstr='');

CREATE OR REPLACE TABLE stores AS
SELECT store_id, city, CAST(night_enabled AS BOOLEAN) AS night_enabled
FROM read_csv_auto('data/raw/stores.csv');

CREATE OR REPLACE TABLE customers AS
SELECT customer_id, city, CAST(signup_date AS DATE) AS signup_date
FROM read_csv_auto('data/raw/customers.csv');

CREATE OR REPLACE TABLE riders AS
SELECT rider_id, city FROM read_csv_auto('data/raw/riders.csv');

CREATE OR REPLACE TABLE experiment_assignment AS
SELECT customer_id, experiment_group, CAST(assigned_at AS DATE) AS assigned_at
FROM read_csv_auto('data/raw/experiment_assignment.csv');

CREATE OR REPLACE TABLE cost_rider_by_hour AS
SELECT CAST(hour AS INTEGER) AS hour, CAST(rider_cost_per_order AS DOUBLE) AS rider_cost_per_order
FROM read_csv_auto('data/raw/cost_rider_by_hour.csv');

-- -----------------------------------------------------------------------------
-- 0b. NORMALIZE TIMESTAMPS (UTC -> IST +5:30) & CITY SPELLINGS
--     Why normalize BEFORE deduplicating?
--     Because 2,569 duplicate order_ids appear once in legacy_pos (UTC, canonical
--     city) and once in app (IST, misspelled city). After normalization, 100% of
--     duplicate order_ids collapse identically (0 conflicting records).
-- -----------------------------------------------------------------------------
CREATE OR REPLACE TABLE orders_normalized AS
SELECT
    order_id,
    customer_id,
    store_id,
    rider_id,
    city AS city_raw,
    CASE lower(trim(city))
        WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bangalore' THEN 'Bengaluru'
        WHEN 'blr'       THEN 'Bengaluru'
        WHEN 'mumbai'    THEN 'Mumbai'
        WHEN 'bombay'    THEN 'Mumbai'
        WHEN 'mum'       THEN 'Mumbai'
        WHEN 'gurugram'  THEN 'Gurugram'
        WHEN 'gurgaon'   THEN 'Gurugram'
        WHEN 'ggn'       THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd'       THEN 'Hyderabad'
        ELSE trim(city)
    END AS city,
    created_at AS created_at_raw,
    source_system,
    (created_at LIKE '%Z') AS is_utc,
    CASE
        WHEN created_at LIKE '%Z'
            THEN TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP)
                 + INTERVAL '330 minutes'
        ELSE TRY_CAST(created_at AS TIMESTAMP)
    END AS created_at_ist,
    status,
    TRY_CAST(gmv AS DOUBLE) AS gmv,
    TRY_CAST(discount AS DOUBLE) AS discount,
    TRY_CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    promo_code,
    TRY_CAST(promised_minutes AS INTEGER) AS promised_minutes,
    TRY_CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    (lower(is_test) = 'true') AS is_test
FROM raw_orders;

-- Deduplicate on order_id (preferring app record when tied — all normalized fields match)
CREATE OR REPLACE TABLE orders_dedup AS
SELECT DISTINCT ON (order_id) *
FROM orders_normalized
ORDER BY order_id, (source_system = 'app') DESC;

-- Extract clean refunds (negative GMV rows suffixed with '-R', linked by base order_id)
CREATE OR REPLACE TABLE refunds_clean AS
SELECT
    regexp_replace(order_id, '-R$', '') AS order_id,
    ABS(gmv) AS refund_gmv,
    created_at_ist AS refunded_at_ist
FROM orders_dedup
WHERE status = 'REFUNDED' AND is_test = false;

-- Final clean delivered orders table with cost_sheet.json & cost_rider_by_hour.csv joined
CREATE OR REPLACE TABLE orders_clean AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.city,
    s.night_enabled,
    o.created_at_ist,
    CAST(o.created_at_ist AS DATE) AS order_date,
    CAST(floor(date_diff('day', DATE '2026-08-03', CAST(o.created_at_ist AS DATE)) / 7) + 1 AS INTEGER) AS week_num,
    EXTRACT(hour FROM o.created_at_ist)::INTEGER AS order_hour,
    CASE WHEN EXTRACT(hour FROM o.created_at_ist) < 4 THEN 'Night' ELSE 'Day' END AS period,
    (EXTRACT(hour FROM o.created_at_ist) < 4) AS is_night,
    (o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch,
    o.gmv,
    o.discount,
    o.delivery_fee,
    COALESCE(o.promo_code, 'NONE') AS promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    (o.delivered_minutes <= o.promised_minutes) AS is_on_time,
    COALESCE(r.refund_gmv, 0.0) AS refund_gmv,
    (r.order_id IS NOT NULL) AS is_refunded,
    o.gmv - COALESCE(r.refund_gmv, 0.0) AS net_gmv,
    0.22 * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    0.22 * (o.gmv - o.discount - COALESCE(r.refund_gmv, 0.0)) + o.delivery_fee AS net_revenue_post_refund,
    c.rider_cost_per_order AS rider_cost,
    7.0 AS packaging_cost,
    e.experiment_group
FROM orders_dedup o
JOIN stores s ON o.store_id = s.store_id
JOIN cost_rider_by_hour c ON EXTRACT(hour FROM o.created_at_ist)::INTEGER = c.hour
JOIN experiment_assignment e ON o.customer_id = e.customer_id
LEFT JOIN refunds_clean r ON o.order_id = r.order_id
WHERE o.status = 'DELIVERED' AND o.is_test = false;

-- Complete grid of night-enabled store-nights since launch (16 stores × 56 nights = 896)
-- Includes store-nights with 0 orders so fixed costs are never under-counted.
CREATE OR REPLACE TABLE store_nights AS
WITH nights AS (
    SELECT CAST(d AS DATE) AS order_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL '1 day') t(d)
),
night_stores AS (
    SELECT store_id, city FROM stores WHERE night_enabled = true
),
night_orders AS (
    SELECT store_id, order_date, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY store_id, order_date
)
SELECT
    n.order_date,
    s.store_id,
    s.city,
    COALESCE(o.night_orders, 0) AS night_orders,
    2300.0 AS store_night_cost
FROM nights n
CROSS JOIN night_stores s
LEFT JOIN night_orders o
    ON n.order_date = o.order_date AND s.store_id = o.store_id;


-- =============================================================================
-- Q1. How many delivered orders are there after cleaning (all 16 weeks)?
--     Answer: 316,981
-- =============================================================================
SELECT COUNT(*) AS clean_delivered_orders
FROM orders_clean;


-- =============================================================================
-- Q2. Net GMV (GMV minus refunds) by city since launch, ranked.
--     Answer: #1 Bengaluru ₹3,21,23,771.74 | #2 Mumbai ₹2,91,64,027.49
--             #3 Gurugram  ₹1,70,17,372.66 | #4 Hyderabad ₹1,68,15,852.52
-- =============================================================================
SELECT
    RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS rank,
    city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv_inr,
    ROUND(SUM(net_gmv), 2) AS net_gmv_inr
FROM orders_clean
WHERE since_launch
GROUP BY city
ORDER BY net_gmv_inr DESC;


-- =============================================================================
-- Q3. Share of orders since launch that are night orders (%).
--     Answer: 16.89% (29,343 / 173,726)
-- =============================================================================
SELECT
    COUNT(*) AS total_orders_since_launch,
    COUNT(*) FILTER (WHERE is_night) AS night_orders,
    COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 4) AS night_share_pct
FROM orders_clean
WHERE since_launch;


-- =============================================================================
-- Q4. Average order value (GMV) of night and day orders since launch.
--     Answer: Night ₹475.08 | Day ₹575.30
-- =============================================================================
SELECT
    period,
    COUNT(*) AS orders,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr,
    ROUND(MEDIAN(gmv), 2) AS median_gmv_inr,
    ROUND(AVG(discount), 2) AS avg_discount_inr,
    ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee_inr
FROM orders_clean
WHERE since_launch
GROUP BY period
ORDER BY period DESC;


-- =============================================================================
-- Q5. On-time % (delivered_minutes <= promised_minutes) for night and day
--     since launch. (Strict '<' shown alongside for transparency.)
--     Answer: Night 80.31% (avg 12.51 vs 15 min) | Day 66.58% (avg 9.12 vs 10 min)
-- =============================================================================
SELECT
    period,
    COUNT(*) AS orders,
    COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct_le,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes < promised_minutes THEN 1.0 ELSE 0.0 END), 4) AS on_time_pct_lt,
    ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min,
    ROUND(AVG(promised_minutes), 2) AS avg_promised_min
FROM orders_clean
WHERE since_launch
GROUP BY period
ORDER BY period DESC;


-- =============================================================================
-- Q6. Contribution margin per order for night and day since launch.
--     Formula (cost_sheet.json):
--       Net Revenue = 0.22 * (GMV - discount) + delivery_fee
--       CM = Net Revenue - rider_cost - packaging_cost - night_store_cost
--     Night store cost = 896 store-nights * ₹2,300 = ₹20,60,800 (all 16 night stores)
--     Answer: Night -₹21.52/order (-₹6,31,513.43 total) | Day +₹97.17/order (+₹1,40,30,313.76)
--             Post-refund sensitivity: Night -₹24.36/order | Day +₹94.88/order
-- =============================================================================
WITH order_agg AS (
    SELECT
        period,
        COUNT(*) AS orders,
        SUM(net_revenue) AS net_revenue,
        SUM(net_revenue_post_refund) AS net_revenue_post_refund,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM orders_clean
    WHERE since_launch
    GROUP BY period
),
sn_cost AS (
    SELECT SUM(store_night_cost) AS total_night_store_cost
    FROM store_nights
)
SELECT
    o.period,
    o.orders,
    ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
    ROUND(o.rider_cost / o.orders, 2) AS rider_cost_per_order,
    ROUND(o.packaging_cost / o.orders, 2) AS packaging_cost_per_order,
    ROUND(CASE WHEN o.period = 'Night' THEN s.total_night_store_cost / o.orders ELSE 0.0 END, 2) AS store_cost_per_order,
    ROUND((o.net_revenue - o.rider_cost - o.packaging_cost
           - CASE WHEN o.period = 'Night' THEN s.total_night_store_cost ELSE 0.0 END) / o.orders, 2) AS cm_per_order_inr,
    ROUND((o.net_revenue_post_refund - o.rider_cost - o.packaging_cost
           - CASE WHEN o.period = 'Night' THEN s.total_night_store_cost ELSE 0.0 END) / o.orders, 2) AS cm_per_order_post_refund_inr,
    ROUND(o.net_revenue - o.rider_cost - o.packaging_cost
          - CASE WHEN o.period = 'Night' THEN s.total_night_store_cost ELSE 0.0 END, 2) AS total_cm_inr
FROM order_agg o
CROSS JOIN sn_cost s
ORDER BY o.period DESC;


-- =============================================================================
-- Q7. Which city has the most negative contribution margin per night order?
--     Answer: Hyderabad (-₹52.14/night order, -₹54.67 post-refund)
--             (Gurugram is #2 at -₹50.65/order, slightly larger total loss -₹2,65,380)
-- =============================================================================
WITH city_orders AS (
    SELECT
        city,
        COUNT(*) AS night_orders,
        SUM(net_revenue) AS net_revenue,
        SUM(net_revenue_post_refund) AS net_revenue_post_refund,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY city
),
city_sn AS (
    SELECT city, COUNT(*) AS store_nights, SUM(store_night_cost) AS night_store_cost
    FROM store_nights
    GROUP BY city
)
SELECT
    o.city,
    o.night_orders,
    s.store_nights,
    ROUND(o.night_orders / s.store_nights, 2) AS orders_per_store_night,
    ROUND(o.net_revenue / o.night_orders, 2) AS net_rev_per_order,
    ROUND(s.night_store_cost / o.night_orders, 2) AS store_cost_per_order,
    ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - s.night_store_cost) / o.night_orders, 2) AS cm_per_night_order_inr,
    ROUND((o.net_revenue_post_refund - o.rider_cost - o.packaging_cost - s.night_store_cost) / o.night_orders, 2) AS cm_per_night_order_post_refund_inr,
    ROUND(o.net_revenue - o.rider_cost - o.packaging_cost - s.night_store_cost, 2) AS total_night_cm_inr
FROM city_orders o
JOIN city_sn s ON o.city = s.city
ORDER BY cm_per_night_order_inr ASC;


-- =============================================================================
-- Q8. Night repeat rate: of customers with >=1 night order since launch,
--     what % placed 2 or more?
--     Answer: 85.72% (7,687 / 8,968 customers)
-- =============================================================================
WITH night_cust AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_night_customers,
    ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 4) AS night_repeat_rate_pct,
    ROUND(AVG(night_orders), 3) AS avg_night_orders_per_customer
FROM night_cust;


-- =============================================================================
-- Q9. Refund rate (refunded GMV as % of GMV) for night and day since launch.
--     Answer: Night 2.72% (₹3,78,998 / ₹1,39,40,154) | Day 1.81% (₹15,03,783 / ₹8,30,63,651)
-- =============================================================================
SELECT
    period,
    COUNT(*) AS orders,
    COUNT(*) FILTER (WHERE is_refunded) AS refunded_orders,
    ROUND(100.0 * COUNT(*) FILTER (WHERE is_refunded) / COUNT(*), 4) AS refunded_order_pct,
    ROUND(SUM(gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(refund_gmv), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 4) AS refund_rate_gmv_pct
FROM orders_clean
WHERE since_launch
GROUP BY period
ORDER BY period DESC;


-- =============================================================================
-- Q10. How many duplicate order rows did you remove?
--      Answer: 3,702 (340,249 raw rows - 336,547 distinct order_ids)
--      Note: Naive exact-row dedup only catches 1,133 rows — 2,569 are cross-system
--            duplicates differing in timestamp format (UTC vs IST) or city spelling.
-- =============================================================================
SELECT
    COUNT(*) AS raw_rows,
    COUNT(DISTINCT order_id) AS distinct_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;


-- =============================================================================
-- Q11. How many raw rows have timestamps stamped in UTC?
--      Answer: 102,224 raw rows (all source_system = 'legacy_pos', ending in 'Z')
-- =============================================================================
SELECT
    COUNT(*) FILTER (WHERE created_at LIKE '%Z') AS raw_utc_rows,
    COUNT(DISTINCT order_id) FILTER (WHERE created_at LIKE '%Z') AS distinct_utc_order_ids,
    COUNT(*) AS total_raw_rows,
    ROUND(100.0 * COUNT(*) FILTER (WHERE created_at LIKE '%Z') / COUNT(*), 2) AS pct_utc_rows
FROM raw_orders;


-- =============================================================================
-- Q12. Experiment: night orders per assigned user in free_delivery vs control
--      since launch, and % lift.
--      Answer: free_delivery 0.7467 (15,754 / 21,098) vs control 0.6501 (13,589 / 20,902)
--              Absolute lift: +0.0966 orders/user | % lift: +14.86% (p = 1.66e-10)
-- =============================================================================
WITH user_night AS (
    SELECT
        customer_id,
        COUNT(*) FILTER (WHERE is_night) AS night_orders
    FROM orders_clean
    WHERE since_launch
    GROUP BY customer_id
),
exp_metrics AS (
    SELECT
        e.experiment_group,
        COUNT(*) AS assigned_users,
        SUM(COALESCE(u.night_orders, 0)) AS night_orders,
        AVG(COALESCE(u.night_orders, 0)) AS night_orders_per_user
    FROM experiment_assignment e
    LEFT JOIN user_night u ON e.customer_id = u.customer_id
    GROUP BY e.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    night_orders,
    ROUND(night_orders_per_user, 6) AS night_orders_per_user,
    ROUND(100.0 * (
        night_orders_per_user
        / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ()
        - 1
    ), 4) AS lift_pct_vs_control
FROM exp_metrics
ORDER BY experiment_group;
