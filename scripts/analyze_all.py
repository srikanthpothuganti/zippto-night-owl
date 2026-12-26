"""
Zippto Night Owl — Complete Data Cleaning, All 12 Answers, Sensitivity Checks & Deep-Dive Export.
All core calculations run in DuckDB SQL so SQL queries and Python outputs match 100%.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".pydeps"))

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
PROCESSED.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()

# Load cost sheet
with open(RAW / "cost_sheet.json") as f:
    cost_sheet = json.load(f)
GM_RATE = float(cost_sheet["gross_margin_on_goods"])
PKG_COST = float(cost_sheet["packaging_cost_per_order"])
STORE_NIGHT_COST = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

# Build canonical cleaned tables in DuckDB
con.execute(f"""
CREATE OR REPLACE TABLE raw_orders AS
SELECT * FROM read_csv('{RAW / 'orders.csv'}', header=true, all_varchar=true, nullstr='');

CREATE OR REPLACE TABLE stores AS
SELECT store_id, city, CAST(night_enabled AS BOOLEAN) AS night_enabled
FROM read_csv_auto('{RAW / 'stores.csv'}');

CREATE OR REPLACE TABLE customers AS
SELECT customer_id, city, CAST(signup_date AS DATE) AS signup_date
FROM read_csv_auto('{RAW / 'customers.csv'}');

CREATE OR REPLACE TABLE riders AS
SELECT rider_id, city FROM read_csv_auto('{RAW / 'riders.csv'}');

CREATE OR REPLACE TABLE experiment_assignment AS
SELECT customer_id, experiment_group, CAST(assigned_at AS DATE) AS assigned_at
FROM read_csv_auto('{RAW / 'experiment_assignment.csv'}');

CREATE OR REPLACE TABLE cost_rider_by_hour AS
SELECT CAST(hour AS INTEGER) AS hour, CAST(rider_cost_per_order AS DOUBLE) AS rider_cost_per_order
FROM read_csv_auto('{RAW / 'cost_rider_by_hour.csv'}');
""")

# Normalized staging (before dedup) to verify duplicates collapse cleanly
con.execute("""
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
        WHEN 'blr' THEN 'Bengaluru'
        WHEN 'mumbai' THEN 'Mumbai'
        WHEN 'bombay' THEN 'Mumbai'
        WHEN 'mum' THEN 'Mumbai'
        WHEN 'gurugram' THEN 'Gurugram'
        WHEN 'gurgaon' THEN 'Gurugram'
        WHEN 'ggn' THEN 'Gurugram'
        WHEN 'hyderabad' THEN 'Hyderabad'
        WHEN 'hyd' THEN 'Hyderabad'
        ELSE trim(city)
    END AS city,
    created_at AS created_at_raw,
    source_system,
    (created_at LIKE '%Z') AS is_utc,
    CASE
        WHEN created_at LIKE '%Z'
            THEN TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '330 minutes'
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
""")

print("=== CHECK 1: DO ALL DUPLICATES COLLAPSE AFTER NORMALIZATION? ===")
print(con.execute("""
    SELECT COUNT(*) AS non_identical_dups_after_norm
    FROM (
        SELECT order_id
        FROM (
            SELECT DISTINCT order_id, customer_id, store_id, rider_id, city, created_at_ist,
                            status, gmv, discount, delivery_fee, promo_code,
                            promised_minutes, delivered_minutes, is_test
            FROM orders_normalized
        )
        GROUP BY order_id
        HAVING COUNT(*) > 1
    )
""").df().to_string(index=False))

# Check dates 2026-11-22 and 2026-11-23 and pre-launch night orders
print("\n=== CHECK 2: TAIL DATES (2026-11-22 & 2026-11-23) ===")
print(con.execute("""
    SELECT CAST(created_at_ist AS DATE) AS dt, EXTRACT(hour FROM created_at_ist) AS hr, COUNT(*) AS cnt
    FROM orders_normalized
    WHERE CAST(created_at_ist AS DATE) >= DATE '2026-11-22'
    GROUP BY 1, 2
    ORDER BY 1, 2
""").df().to_string(index=False))

print("\n=== CHECK 3: PRE-LAUNCH NIGHT HOURS (0-3 IST) ===")
print(con.execute("""
    SELECT CAST(created_at_ist AS DATE) AS dt, EXTRACT(hour FROM created_at_ist) AS hr, COUNT(*) AS cnt
    FROM orders_normalized
    WHERE created_at_ist < TIMESTAMP '2026-09-28 00:00:00'
      AND EXTRACT(hour FROM created_at_ist) < 4
    GROUP BY 1, 2
    ORDER BY 1, 2
    LIMIT 12
""").df().to_string(index=False))

print("\n=== CHECK 4: CHECK IF ANY REFUND TIMESTAMPS ARE PRE-LAUNCH FOR POST-LAUNCH ORDERS ===")
print(con.execute("""
    WITH dedup AS (
        SELECT DISTINCT ON (order_id) *
        FROM orders_normalized
        ORDER BY order_id, (source_system = 'app') DESC
    )
    SELECT
        COUNT(*) AS total_ref,
        COUNT(*) FILTER (WHERE o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS orig_post_launch,
        COUNT(*) FILTER (WHERE o.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' AND r.created_at_ist < TIMESTAMP '2026-09-28 00:00:00') AS ref_before_launch,
        COUNT(*) FILTER (WHERE r.created_at_ist < o.created_at_ist) AS ref_before_orig,
        AVG(date_diff('minute', o.created_at_ist, r.created_at_ist)) / 60.0 AS avg_hrs_to_refund
    FROM dedup r
    JOIN dedup o ON regexp_replace(r.order_id, '-R$', '') = o.order_id
    WHERE r.status = 'REFUNDED' AND r.is_test = false
""").df().T.to_string())

# Check duplicate priority: does picking app vs legacy_pos change anything after normalization? No, verified above!
con.execute(f"""
CREATE OR REPLACE TABLE orders_dedup AS
SELECT DISTINCT ON (order_id) *
FROM orders_normalized
ORDER BY order_id, (source_system = 'app') DESC;

CREATE OR REPLACE TABLE refunds_clean AS
SELECT
    regexp_replace(order_id, '-R$', '') AS order_id,
    ABS(gmv) AS refund_gmv,
    created_at_ist AS refunded_at_ist
FROM orders_dedup
WHERE status = 'REFUNDED' AND is_test = false;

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
    EXTRACT(dow FROM o.created_at_ist)::INTEGER AS dow, -- 0=Sun..6=Sat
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
    {GM_RATE} * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
    {GM_RATE} * (o.gmv - o.discount - COALESCE(r.refund_gmv, 0.0)) + o.delivery_fee AS net_revenue_post_refund,
    c.rider_cost_per_order AS rider_cost,
    {PKG_COST} AS packaging_cost,
    e.experiment_group
FROM orders_dedup o
JOIN stores s ON o.store_id = s.store_id
JOIN cost_rider_by_hour c ON EXTRACT(hour FROM o.created_at_ist)::INTEGER = c.hour
JOIN experiment_assignment e ON o.customer_id = e.customer_id
LEFT JOIN refunds_clean r ON o.order_id = r.order_id
WHERE o.status = 'DELIVERED' AND o.is_test = false;
""")

# Check week_num distribution & dates
print("\n=== CHECK 5: WEEK DISTRIBUTION (WEEKS 1-16) ===")
print(con.execute("""
    SELECT week_num, MIN(order_date) AS min_dt, MAX(order_date) AS max_dt,
           COUNT(*) AS total_orders,
           COUNT(*) FILTER (WHERE is_night) AS night_orders,
           COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
           COUNT(*) FILTER (WHERE since_launch) AS post_launch
    FROM orders_clean
    GROUP BY 1
    ORDER BY 1
""").df().to_string(index=False))

# Check store-night cost allocation (exact 56 nights from 2026-09-28 to 2026-11-22)
con.execute(f"""
CREATE OR REPLACE TABLE store_nights AS
WITH nights AS (
    SELECT CAST(d AS DATE) AS order_date
    FROM generate_series(DATE '2026-09-28', DATE '2026-11-22', INTERVAL '1 day') t(d)
),
ns AS (
    SELECT store_id, city FROM stores WHERE night_enabled = true
),
agg AS (
    SELECT store_id, order_date, COUNT(*) AS night_orders
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY 1, 2
)
SELECT
    n.order_date,
    s.store_id,
    s.city,
    COALESCE(a.night_orders, 0) AS night_orders,
    {STORE_NIGHT_COST} AS store_night_cost
FROM nights n
CROSS JOIN ns s
LEFT JOIN agg a ON n.order_date = a.order_date AND s.store_id = a.store_id;
""")

print("\n" + "="*80)
print("ALL 12 BUSINESS QUESTIONS — OFFICIAL ANSWERS")
print("="*80)

answers = {}

# Q1
q1 = con.execute("SELECT COUNT(*) FROM orders_clean").fetchone()[0]
answers["Q1"] = int(q1)
print(f"\nQ1. Delivered orders after cleaning (all 16 weeks): {q1:,}")

# Q2
q2_df = con.execute("""
    SELECT
        RANK() OVER (ORDER BY SUM(net_gmv) DESC) AS rank,
        city,
        COUNT(*) AS orders,
        ROUND(SUM(gmv), 2) AS gross_gmv,
        ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
        ROUND(SUM(net_gmv), 2) AS net_gmv
    FROM orders_clean
    WHERE since_launch
    GROUP BY city
    ORDER BY net_gmv DESC
""").df()
answers["Q2"] = q2_df.to_dict(orient="records")
print("\nQ2. Net GMV by city since launch (ranked):")
print(q2_df.to_string(index=False))

# Q3
q3_row = con.execute("""
    SELECT
        COUNT(*) AS total_orders,
        COUNT(*) FILTER (WHERE is_night) AS night_orders,
        COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
        ROUND(100.0 * COUNT(*) FILTER (WHERE is_night) / COUNT(*), 4) AS night_share_pct
    FROM orders_clean
    WHERE since_launch
""").fetchone()
answers["Q3"] = {"total_orders": int(q3_row[0]), "night_orders": int(q3_row[1]), "day_orders": int(q3_row[2]), "night_share_pct": float(q3_row[3])}
print(f"\nQ3. Night order share since launch: {q3_row[3]:.4f}% ({q3_row[1]:,} / {q3_row[0]:,})")

# Q4
q4_df = con.execute("""
    SELECT
        period,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS aov_gmv,
        ROUND(MEDIAN(gmv), 2) AS median_gmv,
        ROUND(AVG(gmv - discount), 2) AS avg_net_gmv_after_disc,
        ROUND(AVG(discount), 2) AS avg_discount,
        ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee
    FROM orders_clean
    WHERE since_launch
    GROUP BY period
    ORDER BY period DESC
""").df()
answers["Q4"] = q4_df.to_dict(orient="records")
print("\nQ4. Average order value (GMV) since launch:")
print(q4_df.to_string(index=False))

# Q5
q5_df = con.execute("""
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
    ORDER BY period DESC
""").df()
answers["Q5"] = q5_df.to_dict(orient="records")
print("\nQ5. On-time % since launch:")
print(q5_df.to_string(index=False))

# Q6 (primary: cost_sheet formula + sensitivity post-refund)
q6_df = con.execute("""
    WITH order_agg AS (
        SELECT
            period,
            COUNT(*) AS orders,
            SUM(gmv) AS gmv,
            SUM(discount) AS discount,
            SUM(delivery_fee) AS delivery_fee,
            SUM(refund_gmv) AS refund_gmv,
            SUM(net_revenue) AS net_revenue,
            SUM(net_revenue_post_refund) AS net_revenue_post_refund,
            SUM(rider_cost) AS rider_cost,
            SUM(packaging_cost) AS packaging_cost
        FROM orders_clean
        WHERE since_launch
        GROUP BY period
    ),
    sn_cost AS (
        SELECT SUM(store_night_cost) AS total_night_store_cost FROM store_nights
    )
    SELECT
        o.period,
        o.orders,
        ROUND(o.net_revenue / o.orders, 2) AS net_rev_per_order,
        ROUND(o.rider_cost / o.orders, 2) AS rider_per_order,
        ROUND(o.packaging_cost / o.orders, 2) AS pkg_per_order,
        ROUND(CASE WHEN o.period = 'Night' THEN s.total_night_store_cost / o.orders ELSE 0.0 END, 2) AS store_cost_per_order,
        ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - CASE WHEN o.period = 'Night' THEN s.total_night_store_cost ELSE 0.0 END) / o.orders, 2) AS cm_per_order,
        ROUND((o.net_revenue_post_refund - o.rider_cost - o.packaging_cost - CASE WHEN o.period = 'Night' THEN s.total_night_store_cost ELSE 0.0 END) / o.orders, 2) AS cm_per_order_post_refund,
        ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - CASE WHEN o.period = 'Night' THEN s.total_night_store_cost ELSE 0.0 END), 2) AS total_cm_inr,
        ROUND((o.net_revenue_post_refund - o.rider_cost - o.packaging_cost - CASE WHEN o.period = 'Night' THEN s.total_night_store_cost ELSE 0.0 END), 2) AS total_cm_post_refund_inr,
        ROUND(CASE WHEN o.period = 'Night' THEN s.total_night_store_cost ELSE 0.0 END, 2) AS night_store_cost_inr
    FROM order_agg o CROSS JOIN sn_cost s
    ORDER BY o.period DESC
""").df()
answers["Q6"] = q6_df.to_dict(orient="records")
print("\nQ6. Contribution margin per order since launch (cost_sheet.json formula + post-refund sensitivity):")
print(q6_df.to_string(index=False))

# Q7
q7_df = con.execute("""
    WITH city_orders AS (
        SELECT
            city,
            COUNT(*) AS night_orders,
            SUM(gmv) AS gmv,
            SUM(discount) AS discount,
            SUM(delivery_fee) AS delivery_fee,
            SUM(refund_gmv) AS refund_gmv,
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
        ROUND(o.rider_cost / o.night_orders, 2) AS rider_per_order,
        ROUND(o.packaging_cost / o.night_orders, 2) AS pkg_per_order,
        ROUND(s.night_store_cost / o.night_orders, 2) AS store_cost_per_order,
        ROUND((o.net_revenue - o.rider_cost - o.packaging_cost - s.night_store_cost) / o.night_orders, 2) AS cm_per_order,
        ROUND((o.net_revenue_post_refund - o.rider_cost - o.packaging_cost - s.night_store_cost) / o.night_orders, 2) AS cm_per_order_post_refund,
        ROUND(o.net_revenue - o.rider_cost - o.packaging_cost - s.night_store_cost, 2) AS total_night_cm_inr
    FROM city_orders o
    JOIN city_sn s ON o.city = s.city
    ORDER BY cm_per_order ASC
""").df()
answers["Q7"] = q7_df.to_dict(orient="records")
print("\nQ7. Night contribution margin per order by city (most negative first):")
print(q7_df.to_string(index=False))

# Q8
q8_row = con.execute("""
    WITH cust AS (
        SELECT customer_id, COUNT(*) AS night_orders
        FROM orders_clean
        WHERE since_launch AND is_night
        GROUP BY customer_id
    )
    SELECT
        COUNT(*) AS night_customers,
        COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
        ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2) / COUNT(*), 4) AS repeat_rate_pct,
        ROUND(AVG(night_orders), 3) AS avg_night_orders_per_night_cust,
        MAX(night_orders) AS max_night_orders
    FROM cust
""").fetchone()
answers["Q8"] = {
    "night_customers": int(q8_row[0]),
    "repeat_customers": int(q8_row[1]),
    "repeat_rate_pct": float(q8_row[2]),
    "avg_night_orders": float(q8_row[3]),
    "max_night_orders": int(q8_row[4]),
}
print(f"\nQ8. Night repeat rate: {q8_row[2]:.4f}% ({q8_row[1]:,} / {q8_row[0]:,} customers; avg {q8_row[3]:.3f} orders, max {q8_row[4]})")

# Q9
q9_df = con.execute("""
    SELECT
        period,
        COUNT(*) AS orders,
        COUNT(*) FILTER (WHERE is_refunded) AS refunded_orders,
        ROUND(100.0 * COUNT(*) FILTER (WHERE is_refunded) / COUNT(*), 4) AS refunded_order_rate_pct,
        ROUND(SUM(gmv), 2) AS total_gmv,
        ROUND(SUM(refund_gmv), 2) AS total_refund_gmv,
        ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 4) AS refund_rate_gmv_pct
    FROM orders_clean
    WHERE since_launch
    GROUP BY period
    ORDER BY period DESC
""").df()
answers["Q9"] = q9_df.to_dict(orient="records")
print("\nQ9. Refund rate (refunded GMV % of GMV) since launch:")
print(q9_df.to_string(index=False))

# Q10
q10_df = con.execute("""
    SELECT
        COUNT(*) AS raw_rows,
        COUNT(DISTINCT order_id) AS distinct_order_ids,
        COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
    FROM raw_orders
""").df()
answers["Q10"] = q10_df.to_dict(orient="records")[0]
print("\nQ10. Duplicate order rows removed:")
print(q10_df.to_string(index=False))

# Q11
q11_df = con.execute("""
    SELECT
        COUNT(*) FILTER (WHERE is_utc) AS raw_utc_rows,
        COUNT(DISTINCT order_id) FILTER (WHERE is_utc) AS distinct_utc_order_ids,
        COUNT(*) AS total_raw_rows,
        ROUND(100.0 * COUNT(*) FILTER (WHERE is_utc) / COUNT(*), 2) AS utc_pct
    FROM orders_normalized
""").df()
answers["Q11"] = q11_df.to_dict(orient="records")[0]
print("\nQ11. Raw rows stamped in UTC:")
print(q11_df.to_string(index=False))

# Q12 + statistical tests
exp_user_df = con.execute("""
    WITH user_orders AS (
        SELECT
            customer_id,
            COUNT(*) FILTER (WHERE is_night) AS night_orders,
            COUNT(*) FILTER (WHERE NOT is_night) AS day_orders,
            COUNT(*) AS total_orders,
            SUM(gmv) FILTER (WHERE is_night) AS night_gmv,
            SUM(delivery_fee) FILTER (WHERE is_night) AS night_delivery_fee,
            SUM(net_revenue - rider_cost - packaging_cost) FILTER (WHERE is_night) AS night_var_cm,
            COUNT(*) FILTER (WHERE is_night AND week_num BETWEEN 9 AND 12) AS night_w9_12,
            COUNT(*) FILTER (WHERE is_night AND week_num BETWEEN 13 AND 16) AS night_w13_16
        FROM orders_clean
        WHERE since_launch
        GROUP BY customer_id
    )
    SELECT
        e.customer_id,
        e.experiment_group,
        c.city,
        COALESCE(u.night_orders, 0) AS night_orders,
        COALESCE(u.day_orders, 0) AS day_orders,
        COALESCE(u.total_orders, 0) AS total_orders,
        COALESCE(u.night_gmv, 0.0) AS night_gmv,
        COALESCE(u.night_delivery_fee, 0.0) AS night_delivery_fee,
        COALESCE(u.night_var_cm, 0.0) AS night_var_cm,
        COALESCE(u.night_w9_12, 0) AS night_w9_12,
        COALESCE(u.night_w13_16, 0) AS night_w13_16
    FROM experiment_assignment e
    JOIN customers c ON e.customer_id = c.customer_id
    LEFT JOIN user_orders u ON e.customer_id = u.customer_id
""").df()

ctrl = exp_user_df[exp_user_df["experiment_group"] == "control"]
treat = exp_user_df[exp_user_df["experiment_group"] == "free_delivery"]

mean_c = ctrl["night_orders"].mean()
mean_t = treat["night_orders"].mean()
lift_pct = (mean_t - mean_c) / mean_c * 100
t_stat, p_val = stats.ttest_ind(treat["night_orders"], ctrl["night_orders"], equal_var=False)
mw_stat, mw_p = stats.mannwhitneyu(treat["night_orders"], ctrl["night_orders"], alternative="two-sided")
diff = mean_t - mean_c
se_diff = np.sqrt(treat["night_orders"].var(ddof=1)/len(treat) + ctrl["night_orders"].var(ddof=1)/len(ctrl))
ci_low, ci_high = diff - 1.96 * se_diff, diff + 1.96 * se_diff

# SRM check (50/50 split)
srm_chi2, srm_p = stats.chisquare([len(ctrl), len(treat)])

# Day order cannibalization check
day_t_stat, day_p_val = stats.ttest_ind(treat["day_orders"], ctrl["day_orders"], equal_var=False)

# Pre-launch balance check
pre_balance = con.execute("""
    SELECT
        e.experiment_group,
        COUNT(DISTINCT e.customer_id) AS users,
        COUNT(o.order_id) AS pre_orders,
        ROUND(COUNT(o.order_id)::DOUBLE / COUNT(DISTINCT e.customer_id), 4) AS pre_orders_per_user
    FROM experiment_assignment e
    LEFT JOIN orders_clean o ON e.customer_id = o.customer_id AND NOT o.since_launch
    GROUP BY e.experiment_group
    ORDER BY e.experiment_group
""").df()

answers["Q12"] = {
    "control_users": int(len(ctrl)),
    "control_night_orders": int(ctrl["night_orders"].sum()),
    "control_night_orders_per_user": round(float(mean_c), 6),
    "free_delivery_users": int(len(treat)),
    "free_delivery_night_orders": int(treat["night_orders"].sum()),
    "free_delivery_night_orders_per_user": round(float(mean_t), 6),
    "lift_abs": round(float(diff), 6),
    "lift_pct": round(float(lift_pct), 4),
    "welch_t": round(float(t_stat), 4),
    "p_value": float(p_val),
    "ci_95_diff": [round(float(ci_low), 6), round(float(ci_high), 6)],
    "ci_95_lift_pct": [round(float(ci_low / mean_c * 100), 2), round(float(ci_high / mean_c * 100), 2)],
    "srm_chi2": round(float(srm_chi2), 4),
    "srm_p_value": round(float(srm_p), 4),
}

print("\nQ12. Experiment results (free_delivery vs control):")
print(f"  Control:       {len(ctrl):,} users, {int(ctrl['night_orders'].sum()):,} night orders, {mean_c:.6f} night orders/user")
print(f"  Free delivery: {len(treat):,} users, {int(treat['night_orders'].sum()):,} night orders, {mean_t:.6f} night orders/user")
print(f"  Abs lift:      +{diff:.6f} (95% CI: [{ci_low:.6f}, {ci_high:.6f}])")
print(f"  % lift:        +{lift_pct:.4f}% (95% CI: [{ci_low/mean_c*100:.2f}%, {ci_high/mean_c*100:.2f}%])")
print(f"  Welch t-test:  t={t_stat:.4f}, p={p_val:.3e} | Mann-Whitney p={mw_p:.3e}")
print(f"  SRM check:     chi2={srm_chi2:.4f}, p={srm_p:.4f}")
print(f"  Day orders/user: control={ctrl['day_orders'].mean():.4f}, free_delivery={treat['day_orders'].mean():.4f} (p={day_p_val:.4f})")
print(f"  Night var CM/user (excl store cost): control=₹{ctrl['night_var_cm'].mean():.2f}, free_delivery=₹{treat['night_var_cm'].mean():.2f}")
print(f"  Night avg del fee: control=₹{ctrl['night_delivery_fee'].sum()/ctrl['night_orders'].sum():.2f}, free_delivery=₹{treat['night_delivery_fee'].sum()/treat['night_orders'].sum():.2f}")
print("\n  Pre-launch balance check:")
print(pre_balance.to_string(index=False))

# Check habit formation: among users who ordered in W9-12, % who also ordered in W13-16
habit_rows = []
for name, grp in [("control", ctrl), ("free_delivery", treat)]:
    w1_users = grp[grp["night_w9_12"] > 0]
    retained = (w1_users["night_w13_16"] > 0).mean() * 100
    any_night = (grp["night_orders"] > 0).mean() * 100
    rep_among_night = (grp[grp["night_orders"] > 0]["night_orders"] >= 2).mean() * 100
    habit_rows.append({
        "group": name,
        "pct_any_night_order": round(any_night, 2),
        "night_repeat_rate_pct": round(rep_among_night, 2),
        "w9_12_night_users": len(w1_users),
        "w13_16_retention_pct": round(retained, 2),
        "mean_night_orders_w9_12": round(grp["night_w9_12"].mean(), 4),
        "mean_night_orders_w13_16": round(grp["night_w13_16"].mean(), 4),
        "total_night_gmv": round(grp["night_gmv"].sum(), 2),
        "total_night_var_cm": round(grp["night_var_cm"].sum(), 2),
    })
print("\n  Experiment Habit & Economics:")
print(pd.DataFrame(habit_rows).to_string(index=False))

# Deep-dive exports for dashboard & report
print("\n" + "="*80)
print("DEEP-DIVE BREAKDOWNS")
print("="*80)

# 1. Weekly trend (all 16 weeks)
weekly_df = con.execute("""
    WITH wk AS (
        SELECT
            week_num,
            MIN(order_date) AS week_start,
            period,
            COUNT(*) AS orders,
            SUM(gmv) AS gmv,
            SUM(discount) AS discount,
            SUM(delivery_fee) AS delivery_fee,
            SUM(refund_gmv) AS refund_gmv,
            SUM(net_revenue) AS net_revenue,
            SUM(rider_cost) AS rider_cost,
            SUM(packaging_cost) AS packaging_cost,
            AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100 AS on_time_pct,
            AVG(gmv) AS aov
        FROM orders_clean
        GROUP BY week_num, period
    ),
    wk_sn AS (
        SELECT
            CAST(floor(date_diff('day', DATE '2026-08-03', order_date) / 7) + 1 AS INTEGER) AS week_num,
            SUM(store_night_cost) AS store_cost
        FROM store_nights
        GROUP BY 1
    )
    SELECT
        w.week_num, w.week_start, w.period, w.orders,
        ROUND(w.gmv, 2) AS gmv,
        ROUND(w.net_revenue, 2) AS net_revenue,
        ROUND(w.rider_cost, 2) AS rider_cost,
        ROUND(w.packaging_cost, 2) AS packaging_cost,
        ROUND(CASE WHEN w.period = 'Night' THEN COALESCE(s.store_cost, 0) ELSE 0 END, 2) AS store_cost,
        ROUND(w.net_revenue - w.rider_cost - w.packaging_cost - CASE WHEN w.period = 'Night' THEN COALESCE(s.store_cost, 0) ELSE 0 END, 2) AS total_cm,
        ROUND((w.net_revenue - w.rider_cost - w.packaging_cost - CASE WHEN w.period = 'Night' THEN COALESCE(s.store_cost, 0) ELSE 0 END) / w.orders, 2) AS cm_per_order,
        ROUND(w.on_time_pct, 2) AS on_time_pct,
        ROUND(w.aov, 2) AS aov
    FROM wk w
    LEFT JOIN wk_sn s ON w.week_num = s.week_num
    ORDER BY w.week_num, w.period DESC
""").df()
print("\nWeekly Night Trend (Weeks 9-16):")
print(weekly_df[weekly_df["period"] == "Night"].to_string(index=False))

# 2. Hourly unit economics (since launch)
hourly_df = con.execute("""
    SELECT
        order_hour,
        CASE WHEN order_hour < 4 THEN 'Night' ELSE 'Day' END AS period,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS aov,
        ROUND(AVG(discount), 2) AS avg_discount,
        ROUND(AVG(delivery_fee), 2) AS avg_del_fee,
        ROUND(AVG(net_revenue), 2) AS avg_net_rev,
        ROUND(AVG(rider_cost), 2) AS rider_cost,
        ROUND(AVG(packaging_cost), 2) AS pkg_cost,
        ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
        ROUND(AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100, 2) AS on_time_pct,
        ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_pct
    FROM orders_clean
    WHERE since_launch
    GROUP BY order_hour
    ORDER BY order_hour
""").df()

# 3. Store-level night economics (16 night-enabled stores)
store_df = con.execute("""
    WITH so AS (
        SELECT
            store_id, city,
            COUNT(*) AS night_orders,
            SUM(gmv) AS gmv,
            SUM(discount) AS discount,
            SUM(delivery_fee) AS delivery_fee,
            SUM(refund_gmv) AS refund_gmv,
            SUM(net_revenue) AS net_revenue,
            SUM(rider_cost) AS rider_cost,
            SUM(packaging_cost) AS packaging_cost,
            AVG(CASE WHEN is_on_time THEN 1.0 ELSE 0.0 END) * 100 AS on_time_pct
        FROM orders_clean
        WHERE since_launch AND is_night
        GROUP BY store_id, city
    ),
    sn AS (
        SELECT store_id, COUNT(*) AS store_nights, SUM(store_night_cost) AS store_cost
        FROM store_nights
        GROUP BY store_id
    )
    SELECT
        so.store_id, so.city, so.night_orders,
        ROUND(so.night_orders / sn.store_nights, 2) AS orders_per_night,
        ROUND(so.gmv / so.night_orders, 2) AS aov,
        ROUND(so.net_revenue / so.night_orders, 2) AS net_rev_per_order,
        ROUND((so.net_revenue - so.rider_cost - so.packaging_cost) / so.night_orders, 2) AS var_cm_per_order,
        ROUND(sn.store_cost / so.night_orders, 2) AS store_cost_per_order,
        ROUND((so.net_revenue - so.rider_cost - so.packaging_cost - sn.store_cost) / so.night_orders, 2) AS cm_per_order,
        ROUND(so.net_revenue - so.rider_cost - so.packaging_cost - sn.store_cost, 2) AS total_cm,
        ROUND(so.on_time_pct, 2) AS on_time_pct
    FROM so JOIN sn ON so.store_id = sn.store_id
    ORDER BY cm_per_order ASC
""").df()
print("\nStore-level Night Economics (16 night-enabled stores):")
print(store_df.to_string(index=False))

# 4. City x Experiment Group
city_exp_df = con.execute("""
    WITH u AS (
        SELECT customer_id, COUNT(*) FILTER (WHERE is_night) AS night_orders
        FROM orders_clean WHERE since_launch GROUP BY 1
    )
    SELECT
        c.city,
        e.experiment_group,
        COUNT(*) AS users,
        SUM(COALESCE(u.night_orders, 0)) AS night_orders,
        ROUND(AVG(COALESCE(u.night_orders, 0)), 4) AS night_orders_per_user
    FROM experiment_assignment e
    JOIN customers c ON e.customer_id = c.customer_id
    LEFT JOIN u ON e.customer_id = u.customer_id
    GROUP BY 1, 2
    ORDER BY 1, 2
""").df()
print("\nExperiment by City:")
print(city_exp_df.to_string(index=False))

# 5. Break-even calculation per city
print("\nBreak-even Orders per Store-Night (current mix):")
for _, r in q7_df.iterrows():
    city = r["city"]
    var_cm = r["net_rev_per_order"] - r["rider_per_order"] - r["pkg_per_order"]
    be = STORE_NIGHT_COST / var_cm if var_cm > 0 else float("inf")
    print(f"  {city:10s}: current={r['orders_per_store_night']:5.2f} ord/store-night | var CM=₹{var_cm:6.2f}/ord | breakeven={be:5.1f} ord/store-night | gap={be - r['orders_per_store_night']:+5.1f}")

# Overall night break-even
night_all = con.execute("""
    SELECT
        COUNT(*) AS n,
        AVG(gmv) AS aov,
        AVG(discount) AS disc,
        AVG(delivery_fee) AS fee,
        AVG(net_revenue) AS rev,
        AVG(rider_cost) AS rider,
        AVG(packaging_cost) AS pkg,
        AVG(net_revenue - rider_cost - packaging_cost) AS var_cm
    FROM orders_clean WHERE since_launch AND is_night
""").fetchone()
overall_be = STORE_NIGHT_COST / night_all[7]
print(f"  OVERALL   : current={night_all[0]/896:5.2f} ord/store-night | var CM=₹{night_all[7]:6.2f}/ord | breakeven={overall_be:5.1f} ord/store-night | gap={overall_be - night_all[0]/896:+5.1f}")

# Also check if control group (paying ₹25 fee!) breaks even faster
print("\nUnit economics by Night Experiment Group (excl store cost):")
print(con.execute("""
    SELECT
        experiment_group,
        COUNT(*) AS night_orders,
        ROUND(AVG(gmv), 2) AS aov,
        ROUND(AVG(discount), 2) AS avg_disc,
        ROUND(AVG(delivery_fee), 2) AS avg_fee,
        ROUND(AVG(net_revenue), 2) AS avg_net_rev,
        ROUND(AVG(rider_cost + packaging_cost), 2) AS var_cost,
        ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order,
        ROUND(2300.0 / AVG(net_revenue - rider_cost - packaging_cost), 1) AS breakeven_ord_per_sn
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY experiment_group
    ORDER BY experiment_group
""").df().to_string(index=False))

# Check promo code breakdown at night
print("\nPromo code breakdown (Night since launch):")
print(con.execute("""
    SELECT
        promo_code,
        COUNT(*) AS orders,
        ROUND(AVG(gmv), 2) AS aov,
        ROUND(AVG(discount), 2) AS avg_disc,
        ROUND(AVG(delivery_fee), 2) AS avg_fee,
        ROUND(AVG(net_revenue - rider_cost - packaging_cost), 2) AS var_cm_per_order
    FROM orders_clean
    WHERE since_launch AND is_night
    GROUP BY promo_code
    ORDER BY orders DESC
""").df().to_string(index=False))

# Export dashboard-ready compact datasets (all small enough for instant Streamlit Cloud load!)
daily_summary = con.execute("""
    SELECT
        order_date,
        week_num,
        city,
        period,
        experiment_group,
        promo_code,
        COUNT(*) AS orders,
        COUNT(*) FILTER (WHERE is_on_time) AS on_time_orders,
        COUNT(*) FILTER (WHERE is_refunded) AS refunded_orders,
        SUM(gmv) AS gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(refund_gmv) AS refund_gmv,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost,
        SUM(delivered_minutes) AS sum_delivered_min,
        SUM(promised_minutes) AS sum_promised_min
    FROM orders_clean
    GROUP BY 1, 2, 3, 4, 5, 6
""").df()
daily_summary.to_parquet(PROCESSED / "daily_summary.parquet", index=False)

# Store-date night summary
store_date_df = con.execute("""
    WITH so AS (
        SELECT
            order_date, week_num, store_id, city, experiment_group,
            COUNT(*) AS orders,
            COUNT(*) FILTER (WHERE is_on_time) AS on_time_orders,
            COUNT(*) FILTER (WHERE is_refunded) AS refunded_orders,
            SUM(gmv) AS gmv,
            SUM(discount) AS discount,
            SUM(delivery_fee) AS delivery_fee,
            SUM(refund_gmv) AS refund_gmv,
            SUM(net_revenue) AS net_revenue,
            SUM(rider_cost) AS rider_cost,
            SUM(packaging_cost) AS packaging_cost
        FROM orders_clean
        WHERE since_launch AND is_night
        GROUP BY 1, 2, 3, 4, 5
    )
    SELECT * FROM so
""").df()
store_date_df.to_parquet(PROCESSED / "store_date_night.parquet", index=False)

sn_df = con.execute("SELECT * FROM store_nights").df()
sn_df.to_parquet(PROCESSED / "store_nights.parquet", index=False)

hourly_df_city = con.execute("""
    SELECT
        city,
        period,
        order_hour,
        experiment_group,
        since_launch,
        COUNT(*) AS orders,
        COUNT(*) FILTER (WHERE is_on_time) AS on_time_orders,
        COUNT(*) FILTER (WHERE is_refunded) AS refunded_orders,
        SUM(gmv) AS gmv,
        SUM(discount) AS discount,
        SUM(delivery_fee) AS delivery_fee,
        SUM(refund_gmv) AS refund_gmv,
        SUM(net_revenue) AS net_revenue,
        SUM(rider_cost) AS rider_cost,
        SUM(packaging_cost) AS packaging_cost
    FROM orders_clean
    GROUP BY 1, 2, 3, 4, 5
""").df()
hourly_df_city.to_parquet(PROCESSED / "hourly_summary.parquet", index=False)

# Customer-level summary for repeat rate & experiment slicing by city
cust_summary = con.execute("""
    WITH u AS (
        SELECT
            customer_id,
            COUNT(*) FILTER (WHERE is_night AND since_launch) AS night_orders_post,
            COUNT(*) FILTER (WHERE NOT is_night AND since_launch) AS day_orders_post,
            COUNT(*) FILTER (WHERE is_night AND week_num BETWEEN 9 AND 12) AS night_w9_12,
            COUNT(*) FILTER (WHERE is_night AND week_num BETWEEN 13 AND 16) AS night_w13_16,
            COUNT(*) FILTER (WHERE NOT since_launch) AS pre_orders,
            SUM(gmv) FILTER (WHERE is_night AND since_launch) AS night_gmv_post
        FROM orders_clean
        GROUP BY 1
    )
    SELECT
        e.customer_id,
        c.city,
        e.experiment_group,
        COALESCE(u.night_orders_post, 0) AS night_orders_post,
        COALESCE(u.day_orders_post, 0) AS day_orders_post,
        COALESCE(u.night_w9_12, 0) AS night_w9_12,
        COALESCE(u.night_w13_16, 0) AS night_w13_16,
        COALESCE(u.pre_orders, 0) AS pre_orders,
        COALESCE(u.night_gmv_post, 0.0) AS night_gmv_post
    FROM experiment_assignment e
    JOIN customers c ON e.customer_id = c.customer_id
    LEFT JOIN u ON e.customer_id = u.customer_id
""").df()
cust_summary.to_parquet(PROCESSED / "customer_summary.parquet", index=False)

# Data cleaning funnel stats
cleaning_funnel = con.execute("""
    WITH raw AS (SELECT * FROM raw_orders),
         norm AS (SELECT * FROM orders_normalized),
         dedup AS (SELECT * FROM orders_dedup)
    SELECT
        (SELECT COUNT(*) FROM raw) AS raw_rows,
        (SELECT COUNT(*) FROM norm WHERE is_utc) AS raw_utc_rows,
        (SELECT COUNT(*) FROM raw) - (SELECT COUNT(*) FROM dedup) AS dup_rows_removed,
        (SELECT COUNT(*) FROM dedup) AS after_dedup,
        (SELECT COUNT(*) FROM dedup WHERE is_test = true) AS test_rows_removed,
        (SELECT COUNT(*) FROM dedup WHERE is_test = false AND status = 'CANCELLED') AS cancelled_rows_removed,
        (SELECT COUNT(*) FROM dedup WHERE is_test = false AND status = 'REFUNDED') AS refund_rows_linked,
        (SELECT COUNT(*) FROM dedup WHERE is_test = false AND status = 'DELIVERED') AS clean_delivered_orders
""").df().to_dict(orient="records")[0]

# Save JSON summary
out_summary = {
    "answers": answers,
    "cleaning_funnel": cleaning_funnel,
    "cost_sheet": cost_sheet,
    "habit_economics": habit_rows,
}
with open(PROCESSED / "answers_summary.json", "w") as f:
    json.dump(out_summary, f, indent=2, default=str)

# Also save parquet exports for CSV-like charts/tables
weekly_df.to_parquet(PROCESSED / "weekly_summary.parquet", index=False)
hourly_df.to_parquet(PROCESSED / "hourly_post_launch.parquet", index=False)
store_df.to_parquet(PROCESSED / "store_summary.parquet", index=False)
city_exp_df.to_parquet(PROCESSED / "city_experiment.parquet", index=False)

# Print data sizes
print("\n=== EXPORTED PROCESSED FILES ===")
for p in sorted(PROCESSED.glob("*")):
    print(f"  {p.name}: {p.stat().st_size / 1024:.1f} KB")
