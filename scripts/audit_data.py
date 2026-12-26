"""Comprehensive data quality audit for Zippto Night Owl dataset."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / ".pydeps"))

import duckdb
import pandas as pd

RAW = ROOT / "data" / "raw"
con = duckdb.connect()

print("=== 1. RAW TABLE ROW COUNTS ===")
for name in ["orders.csv", "customers.csv", "stores.csv", "riders.csv", "experiment_assignment.csv"]:
    cnt = con.execute(f"SELECT COUNT(*) FROM read_csv_auto('{RAW / name}', all_varchar=true)").fetchone()[0]
    print(f"  {name}: {cnt:,}")

print("\n=== 2. COST SHEET & RIDER COST ===")
with open(RAW / "cost_sheet.json") as f:
    print(json.dumps(json.load(f), indent=2))
print(con.execute(f"SELECT * FROM read_csv_auto('{RAW / 'cost_rider_by_hour.csv'}') ORDER BY hour").df().to_string(index=False))

print("\n=== 3. ORDERS SCHEMA (ALL VARCHAR) & NULL CHECK ===")
orders_raw = f"read_csv('{RAW / 'orders.csv'}', header=true, all_varchar=true, nullstr='')"
print(con.execute(f"""
    SELECT
        COUNT(*) AS total_rows,
        COUNT(*) FILTER (WHERE order_id IS NULL) AS null_order_id,
        COUNT(*) FILTER (WHERE customer_id IS NULL) AS null_customer_id,
        COUNT(*) FILTER (WHERE store_id IS NULL) AS null_store_id,
        COUNT(*) FILTER (WHERE rider_id IS NULL) AS null_rider_id,
        COUNT(*) FILTER (WHERE city IS NULL) AS null_city,
        COUNT(*) FILTER (WHERE created_at IS NULL) AS null_created_at,
        COUNT(*) FILTER (WHERE source_system IS NULL) AS null_source_system,
        COUNT(*) FILTER (WHERE status IS NULL) AS null_status,
        COUNT(*) FILTER (WHERE gmv IS NULL) AS null_gmv,
        COUNT(*) FILTER (WHERE discount IS NULL) AS null_discount,
        COUNT(*) FILTER (WHERE delivery_fee IS NULL) AS null_delivery_fee,
        COUNT(*) FILTER (WHERE promo_code IS NULL) AS null_promo_code,
        COUNT(*) FILTER (WHERE promised_minutes IS NULL) AS null_promised_min,
        COUNT(*) FILTER (WHERE delivered_minutes IS NULL) AS null_delivered_min,
        COUNT(*) FILTER (WHERE is_test IS NULL) AS null_is_test
    FROM {orders_raw}
""").df().T.to_string())

print("\n=== 4. SOURCE SYSTEM & TIMESTAMP FORMATS ===")
print(con.execute(f"""
    SELECT
        source_system,
        CASE
            WHEN created_at LIKE '%Z' THEN 'ends_with_Z'
            WHEN created_at LIKE '%+%' THEN 'has_offset'
            WHEN created_at LIKE '%T%' THEN 'has_T_no_tz'
            WHEN regexp_matches(created_at, '^\\d{{4}}-\\d{{2}}-\\d{{2}} \\d{{2}}:\\d{{2}}:\\d{{2}}$') THEN 'YYYY-MM-DD HH:MM:SS'
            ELSE 'OTHER: ' || left(created_at, 25)
        END AS ts_format,
        COUNT(*) AS cnt,
        MIN(created_at) AS min_ts,
        MAX(created_at) AS max_ts
    FROM {orders_raw}
    GROUP BY 1, 2
    ORDER BY cnt DESC
""").df().to_string(index=False))

print("\n=== 5. STATUS & IS_TEST BREAKDOWN ===")
print(con.execute(f"""
    SELECT status, is_test, COUNT(*) AS cnt,
           MIN(TRY_CAST(gmv AS DOUBLE)) AS min_gmv,
           MAX(TRY_CAST(gmv AS DOUBLE)) AS max_gmv,
           COUNT(*) FILTER (WHERE order_id LIKE '%-R') AS has_dash_R,
           COUNT(*) FILTER (WHERE delivered_minutes IS NULL) AS null_del_min
    FROM {orders_raw}
    GROUP BY 1, 2
    ORDER BY cnt DESC
""").df().to_string(index=False))

print("\n=== 6. RAW CITY VALUES (EXACT, WITH REPR QUOTES) ===")
cities = con.execute(f"""
    SELECT city, COUNT(*) AS cnt
    FROM {orders_raw}
    GROUP BY 1
    ORDER BY cnt DESC
""").df()
for _, r in cities.iterrows():
    print(f"  {r['city']!r}: {r['cnt']:,}")

print("\n=== 7. DUPLICATES ANALYSIS ===")
print(con.execute(f"""
    SELECT
        COUNT(*) AS total_raw_rows,
        COUNT(DISTINCT (order_id, customer_id, store_id, rider_id, city, created_at, source_system, status, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test)) AS exact_distinct_rows,
        COUNT(*) - COUNT(DISTINCT (order_id, customer_id, store_id, rider_id, city, created_at, source_system, status, gmv, discount, delivery_fee, promo_code, promised_minutes, delivered_minutes, is_test)) AS exact_dup_excess,
        COUNT(DISTINCT order_id) AS distinct_order_ids,
        COUNT(*) - COUNT(DISTINCT order_id) AS order_id_dup_excess
    FROM {orders_raw}
""").df().T.to_string())

print("\n=== 7b. DUPLICATE ORDER_IDs BY STATUS & IS_TEST ===")
print(con.execute(f"""
    WITH d AS (
        SELECT order_id, status, is_test, COUNT(*) AS n,
               COUNT(DISTINCT city) AS n_city,
               COUNT(DISTINCT created_at) AS n_ts,
               COUNT(DISTINCT gmv) AS n_gmv,
               COUNT(DISTINCT status) AS n_status
        FROM {orders_raw}
        GROUP BY order_id, status, is_test
        HAVING COUNT(*) > 1
    )
    SELECT status, is_test, COUNT(*) AS dup_groups, SUM(n - 1) AS excess_rows,
           SUM(CASE WHEN n_city > 1 THEN 1 ELSE 0 END) AS diff_city,
           SUM(CASE WHEN n_ts > 1 THEN 1 ELSE 0 END) AS diff_ts,
           SUM(CASE WHEN n_gmv > 1 THEN 1 ELSE 0 END) AS diff_gmv
    FROM d
    GROUP BY 1, 2
""").df().to_string(index=False))

print("\n=== 7c. ORDER_IDs APPEARING WITH MULTIPLE STATUSES / IS_TEST ===")
print(con.execute(f"""
    SELECT COUNT(*) AS multi_status_ids FROM (
        SELECT order_id FROM {orders_raw} GROUP BY order_id HAVING COUNT(DISTINCT status) > 1 OR COUNT(DISTINCT is_test) > 1
    )
""").df().to_string(index=False))

print("\n=== 7d. SAMPLE DIFFERING DUPLICATES (IF ANY) ===")
diff_dups = con.execute(f"""
    SELECT * FROM {orders_raw}
    WHERE order_id IN (
        SELECT order_id FROM {orders_raw}
        GROUP BY order_id
        HAVING COUNT(*) > 1 AND (COUNT(DISTINCT gmv) > 1 OR COUNT(DISTINCT created_at) > 1 OR COUNT(DISTINCT city) > 1)
    )
    ORDER BY order_id
    LIMIT 10
""").df()
print(diff_dups.to_string(index=False) if len(diff_dups) else "  None (all duplicate order_ids have identical gmv, created_at, city)")

print("\n=== 7e. CHECK IF ANY NON-EXACT DUPLICATE ORDER_IDs ===")
non_exact = con.execute(f"""
    SELECT order_id, COUNT(*) AS n
    FROM (
        SELECT DISTINCT * FROM {orders_raw}
    )
    GROUP BY order_id
    HAVING COUNT(*) > 1
    LIMIT 10
""").df()
print(f"Non-exact dup order_ids count (top 10 shown): {len(non_exact)}")
if len(non_exact):
    print(non_exact.to_string(index=False))

print("\n=== 7f. CHECK DUPLICATES AMONG UTC ROWS ===")
print(con.execute(f"""
    SELECT
        source_system,
        COUNT(*) AS raw_rows,
        COUNT(DISTINCT order_id) AS distinct_ids,
        COUNT(*) - COUNT(DISTINCT order_id) AS dup_excess
    FROM {orders_raw}
    GROUP BY 1
""").df().to_string(index=False))

print("\n=== 8. TIMESTAMP RANGE IN IST ===")
print(con.execute(f"""
    WITH t AS (
        SELECT
            order_id, status, is_test, source_system, created_at,
            CASE
                WHEN source_system = 'legacy_pos' AND created_at LIKE '%Z'
                    THEN (TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '330 minutes')
                ELSE TRY_CAST(created_at AS TIMESTAMP)
            END AS created_at_ist
        FROM {orders_raw}
    )
    SELECT
        MIN(created_at_ist) AS min_ist,
        MAX(created_at_ist) AS max_ist,
        COUNT(*) FILTER (WHERE created_at_ist IS NULL) AS failed_parse,
        COUNT(*) FILTER (WHERE created_at_ist >= TIMESTAMP '2026-09-28 00:00:00') AS since_launch_rows,
        COUNT(*) FILTER (WHERE created_at_ist < TIMESTAMP '2026-09-28 00:00:00') AS pre_launch_rows
    FROM t
""").df().to_string(index=False))

print("\n=== 9. CHECK BOUNDARY 04:00:00 & NIGHT ORDERS PRE-LAUNCH ===")
print(con.execute(f"""
    WITH t AS (
        SELECT
            order_id, status, is_test,
            CASE
                WHEN created_at LIKE '%Z'
                    THEN (TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '330 minutes')
                ELSE TRY_CAST(created_at AS TIMESTAMP)
            END AS created_at_ist
        FROM {orders_raw}
    )
    SELECT
        created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' AS is_post_launch,
        EXTRACT(hour FROM created_at_ist) AS hr,
        COUNT(*) AS cnt
    FROM t
    WHERE EXTRACT(hour FROM created_at_ist) IN (0,1,2,3,4,23)
    GROUP BY 1, 2
    ORDER BY 1, 2
""").df().to_string(index=False))

print("\n=== 9b. EXACT 00:00:00 AND 04:00:00 TIMESTAMPS ===")
print(con.execute(f"""
    WITH t AS (
        SELECT
            CASE
                WHEN created_at LIKE '%Z'
                    THEN (TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '330 minutes')
                ELSE TRY_CAST(created_at AS TIMESTAMP)
            END AS ts
        FROM {orders_raw}
    )
    SELECT
        COUNT(*) FILTER (WHERE EXTRACT(hour FROM ts) = 0 AND EXTRACT(minute FROM ts) = 0 AND EXTRACT(second FROM ts) = 0) AS exact_00_00_00,
        COUNT(*) FILTER (WHERE EXTRACT(hour FROM ts) = 4 AND EXTRACT(minute FROM ts) = 0 AND EXTRACT(second FROM ts) = 0) AS exact_04_00_00
    FROM t
""").df().to_string(index=False))

print("\n=== 10. REFUND LINKING AUDIT ===")
print(con.execute(f"""
    WITH dedup AS (
        SELECT DISTINCT ON (order_id) *
        FROM {orders_raw}
    ),
    ref AS (
        SELECT
            order_id,
            regexp_replace(order_id, '-R$', '') AS base_order_id,
            status, is_test,
            TRY_CAST(gmv AS DOUBLE) AS gmv,
            TRY_CAST(discount AS DOUBLE) AS discount,
            TRY_CAST(delivery_fee AS DOUBLE) AS delivery_fee,
            created_at, source_system
        FROM dedup
        WHERE status = 'REFUNDED'
    ),
    orig AS (
        SELECT
            order_id, status, is_test,
            TRY_CAST(gmv AS DOUBLE) AS gmv,
            TRY_CAST(discount AS DOUBLE) AS discount,
            TRY_CAST(delivery_fee AS DOUBLE) AS delivery_fee,
            created_at, source_system
        FROM dedup
        WHERE status != 'REFUNDED'
    )
    SELECT
        COUNT(*) AS total_refund_rows,
        COUNT(DISTINCT r.base_order_id) AS distinct_refunded_base_ids,
        COUNT(*) FILTER (WHERE o.order_id IS NULL) AS orphan_refunds,
        COUNT(*) FILTER (WHERE o.status = 'DELIVERED' AND o.is_test = 'False') AS linked_to_clean_delivered,
        COUNT(*) FILTER (WHERE o.status != 'DELIVERED') AS linked_to_non_delivered,
        COUNT(*) FILTER (WHERE o.is_test = 'True') AS linked_to_test,
        COUNT(*) FILTER (WHERE r.is_test = 'True') AS refund_marked_test,
        COUNT(*) FILTER (WHERE ABS(r.gmv + o.gmv) < 0.01) AS full_gmv_refunds,
        COUNT(*) FILTER (WHERE ABS(r.gmv + o.gmv) >= 0.01) AS partial_gmv_refunds,
        COUNT(*) FILTER (WHERE r.discount != 0) AS refund_nonzero_disc,
        COUNT(*) FILTER (WHERE r.delivery_fee != 0) AS refund_nonzero_fee
    FROM ref r
    LEFT JOIN orig o ON r.base_order_id = o.order_id
""").df().T.to_string())

print("\n=== 11. PROMO CODES, NUMERIC RANGES, & DELIVERY MINUTES ===")
print(con.execute(f"""
    WITH dedup AS (SELECT DISTINCT ON (order_id) * FROM {orders_raw})
    SELECT
        promo_code,
        COUNT(*) AS cnt,
        MIN(TRY_CAST(discount AS DOUBLE)) AS min_disc,
        MAX(TRY_CAST(discount AS DOUBLE)) AS max_disc
    FROM dedup
    WHERE status = 'DELIVERED' AND is_test = 'False'
    GROUP BY 1
    ORDER BY cnt DESC
""").df().to_string(index=False))

print("\n=== 11b. PROMISED & DELIVERED MINUTES ===")
print(con.execute(f"""
    WITH dedup AS (SELECT DISTINCT ON (order_id) * FROM {orders_raw})
    SELECT
        TRY_CAST(promised_minutes AS DOUBLE) AS promised_min,
        COUNT(*) AS cnt,
        MIN(TRY_CAST(delivered_minutes AS DOUBLE)) AS min_del,
        AVG(TRY_CAST(delivered_minutes AS DOUBLE)) AS avg_del,
        MAX(TRY_CAST(delivered_minutes AS DOUBLE)) AS max_del,
        COUNT(*) FILTER (WHERE delivered_minutes IS NULL) AS null_del,
        COUNT(*) FILTER (WHERE TRY_CAST(delivered_minutes AS DOUBLE) <= TRY_CAST(promised_minutes AS DOUBLE)) AS on_time_cnt
    FROM dedup
    WHERE status = 'DELIVERED' AND is_test = 'False'
    GROUP BY 1
    ORDER BY 1
""").df().to_string(index=False))

print("\n=== 12. EXPERIMENT ASSIGNMENT & RANDOMIZATION CHECK ===")
print(con.execute(f"""
    SELECT
        experiment_group,
        COUNT(*) AS rows,
        COUNT(DISTINCT customer_id) AS distinct_users,
        MIN(assigned_at) AS min_assigned,
        MAX(assigned_at) AS max_assigned
    FROM read_csv_auto('{RAW / 'experiment_assignment.csv'}')
    GROUP BY 1
""").df().to_string(index=False))

print("\n=== 12b. STORES & CITY MAPPING VS ORDERS ===")
print(con.execute(f"""
    SELECT s.city, s.night_enabled, COUNT(*) AS stores
    FROM read_csv_auto('{RAW / 'stores.csv'}') s
    GROUP BY 1, 2
    ORDER BY 1, 2
""").df().to_string(index=False))

print("\n=== 12c. REFERENTIAL INTEGRITY (ORDERS vs DIMS) ===")
print(con.execute(f"""
    WITH dedup AS (SELECT DISTINCT ON (order_id) * FROM {orders_raw})
    SELECT
        COUNT(*) FILTER (WHERE c.customer_id IS NULL) AS missing_customer,
        COUNT(*) FILTER (WHERE s.store_id IS NULL) AS missing_store,
        COUNT(*) FILTER (WHERE r.rider_id IS NULL) AS missing_rider,
        COUNT(*) FILTER (WHERE e.customer_id IS NULL) AS missing_experiment
    FROM dedup d
    LEFT JOIN read_csv_auto('{RAW / 'customers.csv'}') c ON d.customer_id = c.customer_id
    LEFT JOIN read_csv_auto('{RAW / 'stores.csv'}') s ON d.store_id = s.store_id
    LEFT JOIN read_csv_auto('{RAW / 'riders.csv'}') r ON d.rider_id = r.rider_id
    LEFT JOIN read_csv_auto('{RAW / 'experiment_assignment.csv'}') e ON d.customer_id = e.customer_id
    WHERE d.status = 'DELIVERED' AND d.is_test = 'False'
""").df().to_string(index=False))

print("\n=== 12d. NIGHT ORDERS BY NIGHT-ENABLED FLAG ===")
print(con.execute(f"""
    WITH dedup AS (
        SELECT DISTINCT ON (order_id) *,
            CASE WHEN created_at LIKE '%Z'
                THEN (TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '330 minutes')
                ELSE TRY_CAST(created_at AS TIMESTAMP)
            END AS created_at_ist
        FROM {orders_raw}
    )
    SELECT s.night_enabled,
           EXTRACT(hour FROM d.created_at_ist) < 4 AS is_night,
           COUNT(*) AS cnt
    FROM dedup d
    JOIN read_csv_auto('{RAW / 'stores.csv'}') s ON d.store_id = s.store_id
    WHERE d.status = 'DELIVERED' AND d.is_test = 'False'
      AND d.created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
    GROUP BY 1, 2
    ORDER BY 1, 2
""").df().to_string(index=False))

print("\n=== 12e. STORE-NIGHTS COVERAGE SINCE LAUNCH ===")
print(con.execute(f"""
    WITH dedup AS (
        SELECT DISTINCT ON (order_id) *,
            CASE WHEN created_at LIKE '%Z'
                THEN (TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '330 minutes')
                ELSE TRY_CAST(created_at AS TIMESTAMP)
            END AS created_at_ist
        FROM {orders_raw}
    ),
    dates AS (
        SELECT MIN(CAST(created_at_ist AS DATE)) AS min_dt,
               MAX(CAST(created_at_ist AS DATE)) AS max_dt
        FROM dedup
        WHERE status = 'DELIVERED' AND is_test = 'False'
          AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
    ),
    all_nights AS (
        SELECT d::DATE AS dt
        FROM dates, generate_series(min_dt, max_dt, INTERVAL '1 day') t(d)
    ),
    night_stores AS (
        SELECT store_id, city FROM read_csv_auto('{RAW / 'stores.csv'}') WHERE night_enabled = true
    ),
    sn_orders AS (
        SELECT store_id, CAST(created_at_ist AS DATE) AS dt, COUNT(*) AS orders
        FROM dedup
        WHERE status = 'DELIVERED' AND is_test = 'False'
          AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
          AND EXTRACT(hour FROM created_at_ist) < 4
        GROUP BY 1, 2
    )
    SELECT
        (SELECT COUNT(*) FROM all_nights) AS total_nights,
        (SELECT MIN(dt) FROM all_nights) AS first_night,
        (SELECT MAX(dt) FROM all_nights) AS last_night,
        COUNT(*) AS total_store_nights,
        COUNT(*) FILTER (WHERE COALESCE(o.orders, 0) = 0) AS zero_order_store_nights,
        COUNT(*) FILTER (WHERE COALESCE(o.orders, 0) > 0) AS active_store_nights,
        SUM(COALESCE(o.orders, 0)) AS total_night_orders
    FROM all_nights a
    CROSS JOIN night_stores s
    LEFT JOIN sn_orders o ON s.store_id = o.store_id AND a.dt = o.dt
""").df().T.to_string())

print("\n=== 12f. CHECK ZERO-ORDER STORE-NIGHTS BY CITY ===")
print(con.execute(f"""
    WITH dedup AS (
        SELECT DISTINCT ON (order_id) *,
            CASE WHEN created_at LIKE '%Z'
                THEN (TRY_CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL '330 minutes')
                ELSE TRY_CAST(created_at AS TIMESTAMP)
            END AS created_at_ist
        FROM {orders_raw}
    ),
    dates AS (
        SELECT MIN(CAST(created_at_ist AS DATE)) AS min_dt,
               MAX(CAST(created_at_ist AS DATE)) AS max_dt
        FROM dedup
        WHERE status = 'DELIVERED' AND is_test = 'False'
          AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
    ),
    all_nights AS (
        SELECT d::DATE AS dt FROM dates, generate_series(min_dt, max_dt, INTERVAL '1 day') t(d)
    ),
    night_stores AS (
        SELECT store_id, city FROM read_csv_auto('{RAW / 'stores.csv'}') WHERE night_enabled = true
    ),
    sn_orders AS (
        SELECT store_id, CAST(created_at_ist AS DATE) AS dt, COUNT(*) AS orders
        FROM dedup
        WHERE status = 'DELIVERED' AND is_test = 'False'
          AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
          AND EXTRACT(hour FROM created_at_ist) < 4
        GROUP BY 1, 2
    )
    SELECT
        s.city,
        COUNT(*) AS store_nights,
        COUNT(*) FILTER (WHERE COALESCE(o.orders, 0) = 0) AS zero_order_sn,
        SUM(COALESCE(o.orders, 0)) AS night_orders
    FROM all_nights a
    CROSS JOIN night_stores s
    LEFT JOIN sn_orders o ON s.store_id = o.store_id AND a.dt = o.dt
    GROUP BY 1
    ORDER BY 1
""").df().to_string(index=False))

print("\n=== 12g. CHECK IF ANY STORE-CITY MISMATCH AFTER CLEANING ===")
print(con.execute(f"""
    WITH dedup AS (SELECT DISTINCT ON (order_id) * FROM {orders_raw}),
    cleaned AS (
        SELECT *,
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
            END AS city_clean
        FROM dedup
    )
    SELECT c.city_clean, s.city AS store_city, COUNT(*) AS cnt
    FROM cleaned c
    JOIN read_csv_auto('{RAW / 'stores.csv'}') s ON c.store_id = s.store_id
    WHERE c.city_clean != s.city
    GROUP BY 1, 2
""").df().to_string(index=False))
