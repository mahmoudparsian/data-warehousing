# Deduplicating Rows in a Data Warehouse <br> using `ROW_NUMBER()`

* Database: DuckDB 2.0
* Notebook: [`deduplicating_rows_using_row_number.py`](./deduplicating_rows_using_row_number.py)
  (same data, step by step, with exercises): `marimo edit deduplicating_rows_using_row_number.py`

✅ **Deduplication** is the step (Bronze → Silver) that makes sure every
real-world thing (an order line, a customer) appears **once** in the
warehouse. A **duplicate** is the **same real thing sent twice**.

✅ **Why it matters:** every duplicate that survives into Silver is
counted twice in Gold: revenue, order counts and customer counts are
all inflated, and nobody notices until a report disagrees with the
source system.

✅ **The tool:** `ROW_NUMBER() OVER (PARTITION BY <key> ORDER BY <tie-break>)`
numbers the copies of each key 1, 2, 3, …; keep `1`, remove (and **count**)
the rest. In DuckDB, `QUALIFY` filters on the window result directly.

**Contents**

1. [Where duplicates come from](#1-where-duplicates-come-from)
2. [The Bronze table](#2-the-bronze-table)
3. [Exact duplicate rows](#3-exact-duplicate-rows)
4. [Duplicates by a composite business key](#4-duplicates-by-a-composite-business-key)
5. [Keys that need standardizing first (customers)](#5-keys-that-need-standardizing-first-customers)
6. [Never just delete: keep the removed rows and reconcile](#6-never-just-delete-keep-the-removed-rows-and-reconcile)
7. [Incremental loads: dedup the batch before `MERGE`](#7-incremental-loads-dedup-the-batch-before-merge)
8. [Cheat sheet](#8-cheat-sheet)

---

## 1. Where duplicates come from

| Cause | Example | What the copies look like |
|---|---|---|
| A file is **re-sent** (retry, manual re-upload) | `orders_2026-11-18.csv` arrives twice | Same content, different `_batch_id` / `_ingested_at` |
| A source **export bug** | One line printed twice in the same file | Same content, different `_row_no` |
| **Updates** of the same record | Order 5002 goes from `placed` to `shipped` | Same key, different content, newer `updated_at` |
| **Two systems** describe one entity | CRM and web shop both have Ana López | Same person, different ids and spelling |
| Overlapping extracts / CDC replays | "Last 3 days" exported every day | Mix of all of the above |

So there are **two questions**, and this page answers them in order:

1. **Exact duplicates:** are two rows copies of each other (all business columns equal)?
2. **Key duplicates:** do two rows describe the same thing (same business key), and if so, **which one survives**?

---

## 2. The Bronze table

Bronze keeps the data **as received** plus **lineage** columns
(`_batch_id`, `_source_file`, `_row_no`, `_ingested_at`), so every row can be
traced to the file and line it came from. Here three batches were loaded;
batch 3 is a **re-send** of batch 2.

```sql
CREATE SCHEMA IF NOT EXISTS bronze;
CREATE SCHEMA IF NOT EXISTS silver;

CREATE OR REPLACE TABLE bronze.order_lines (
    order_id     INTEGER,
    line_no      INTEGER,
    sku          VARCHAR,
    qty          INTEGER,
    unit_price   DECIMAL(8, 2),
    status       VARCHAR,
    updated_at   TIMESTAMP,
    _batch_id    INTEGER,
    _source_file VARCHAR,
    _row_no      INTEGER,
    _ingested_at TIMESTAMP
);

INSERT INTO bronze.order_lines VALUES
    -- batch 1: orders_2026-11-17.csv
    (5001, 1, 'BK-101', 1, 24.99, 'placed',  '2026-11-17 10:02:00', 1, 'orders_2026-11-17.csv', 1, '2026-11-17 23:00:00'),
    (5001, 2, 'BK-205', 2, 12.50, 'placed',  '2026-11-17 10:02:00', 1, 'orders_2026-11-17.csv', 2, '2026-11-17 23:00:00'),
    (5001, 2, 'BK-205', 2, 12.50, 'placed',  '2026-11-17 10:02:00', 1, 'orders_2026-11-17.csv', 3, '2026-11-17 23:00:00'), -- export bug
    (5002, 1, 'BK-101', 1, 24.99, 'placed',  '2026-11-17 11:40:00', 1, 'orders_2026-11-17.csv', 4, '2026-11-17 23:00:00'),
    (5003, 1, 'BK-330', 3,  9.99, 'placed',  '2026-11-17 15:15:00', 1, 'orders_2026-11-17.csv', 5, '2026-11-17 23:00:00'),
    -- batch 2: orders_2026-11-18.csv
    (5002, 1, 'BK-101', 1, 24.99, 'shipped', '2026-11-18 08:30:00', 2, 'orders_2026-11-18.csv', 1, '2026-11-18 23:00:00'), -- status update
    (5003, 1, 'BK-330', 2,  9.99, 'placed',  '2026-11-18 12:00:00', 2, 'orders_2026-11-18.csv', 2, '2026-11-18 23:00:00'), -- qty corrected
    (5004, 1, 'BK-205', 1, 12.50, 'placed',  '2026-11-18 09:10:00', 2, 'orders_2026-11-18.csv', 3, '2026-11-18 23:00:00'),
    (5004, 2, 'BK-777', 1, 31.00, 'placed',  '2026-11-18 09:10:00', 2, 'orders_2026-11-18.csv', 4, '2026-11-18 23:00:00'),
    -- batch 3: the same file re-sent the next morning
    (5002, 1, 'BK-101', 1, 24.99, 'shipped', '2026-11-18 08:30:00', 3, 'orders_2026-11-18.csv', 1, '2026-11-19 06:15:00'),
    (5003, 1, 'BK-330', 2,  9.99, 'placed',  '2026-11-18 12:00:00', 3, 'orders_2026-11-18.csv', 2, '2026-11-19 06:15:00'),
    (5004, 1, 'BK-205', 1, 12.50, 'placed',  '2026-11-18 09:10:00', 3, 'orders_2026-11-18.csv', 3, '2026-11-19 06:15:00'),
    (5004, 2, 'BK-777', 1, 31.00, 'placed',  '2026-11-18 09:10:00', 3, 'orders_2026-11-18.csv', 4, '2026-11-19 06:15:00');
```

**Profile before you fix anything:** how many rows, how many distinct
contents, how many distinct business keys?

```sql
SELECT
    COUNT(*)                                     AS bronze_rows,
    COUNT(DISTINCT (_batch_id, _row_no))         AS distinct_lineage_ids,
    (SELECT COUNT(*) FROM (SELECT DISTINCT * EXCLUDE (_batch_id, _source_file, _row_no, _ingested_at)
                           FROM bronze.order_lines)) AS distinct_contents,
    COUNT(DISTINCT (order_id, line_no))          AS distinct_business_keys
FROM bronze.order_lines;
```

<!-- RESULT -->

| bronze_rows | distinct_lineage_ids | distinct_contents | distinct_business_keys |
|------------:|---------------------:|------------------:|-----------------------:|
|          13 |                   13 |                 8 |                      6 |

*(1 row)*

<!-- /RESULT -->

Read it as: 13 rows arrived, 8 different contents (so 13 − 8 = **5 exact copies**),
6 order lines (so 8 − 6 = **2 older versions**). Silver should hold **6 rows**.

---

## 3. Exact duplicate rows

### 3.1 The lineage trap: `SELECT DISTINCT *` finds nothing

```sql
SELECT COUNT(*) AS rows_after_distinct_star
FROM (SELECT DISTINCT * FROM bronze.order_lines);
```

<!-- RESULT -->

| rows_after_distinct_star |
|-------------------------:|
|                       13 |

*(1 row)*

<!-- /RESULT -->

Nothing was removed: every Bronze row has its own `_batch_id` / `_row_no`,
so no two rows are equal **including lineage**. Compare **business columns only**.

### 3.2 See the copies first (`GROUP BY ALL … HAVING`)

```sql
SELECT * EXCLUDE (_batch_id, _source_file, _row_no, _ingested_at),
       COUNT(*)                          AS copies,
       list(_batch_id || ':' || _row_no ORDER BY _batch_id, _row_no) AS lineage
FROM bronze.order_lines
GROUP BY ALL
HAVING COUNT(*) > 1
ORDER BY order_id, line_no;
```

<!-- RESULT -->

| order_id | line_no | sku    | qty | unit_price | status  | updated_at          | copies | lineage    |
|---------:|--------:|--------|----:|-----------:|---------|---------------------|-------:|------------|
|     5001 |       2 | BK-205 |   2 |      12.50 | placed  | 2026-11-17 10:02:00 |      2 | [1:2, 1:3] |
|     5002 |       1 | BK-101 |   1 |      24.99 | shipped | 2026-11-18 08:30:00 |      2 | [2:1, 3:1] |
|     5003 |       1 | BK-330 |   2 |       9.99 | placed  | 2026-11-18 12:00:00 |      2 | [2:2, 3:2] |
|     5004 |       1 | BK-205 |   1 |      12.50 | placed  | 2026-11-18 09:10:00 |      2 | [2:3, 3:3] |
|     5004 |       2 | BK-777 |   1 |      31.00 | placed  | 2026-11-18 09:10:00 |      2 | [2:4, 3:4] |

*(5 rows)*

<!-- /RESULT -->

### 3.3 Three ways to remove exact copies

**(a) `SELECT DISTINCT` on the business columns**: short, but the lineage is lost
(which file did the surviving row come from?).

```sql
SELECT COUNT(*) AS rows_kept
FROM (SELECT DISTINCT * EXCLUDE (_batch_id, _source_file, _row_no, _ingested_at)
      FROM bronze.order_lines);
```

<!-- RESULT -->

| rows_kept |
|----------:|
|         8 |

*(1 row)*

<!-- /RESULT -->

**(b) `ROW_NUMBER()` partitioned by every business column** (recommended): keeps
the whole row, lineage included. `ORDER BY _batch_id, _row_no` keeps the **first
arrival**, so the result is the same on every run.

```sql
SELECT *
FROM bronze.order_lines
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY order_id, line_no, sku, qty, unit_price, status, updated_at
    ORDER BY _batch_id, _row_no
) = 1
ORDER BY order_id, line_no, updated_at;
```

<!-- RESULT -->

| order_id | line_no | sku    | qty | unit_price | status  | updated_at          | _batch_id | _source_file          | _row_no | _ingested_at        |
|---------:|--------:|--------|----:|-----------:|---------|---------------------|----------:|-----------------------|--------:|---------------------|
|     5001 |       1 | BK-101 |   1 |      24.99 | placed  | 2026-11-17 10:02:00 |         1 | orders_2026-11-17.csv |       1 | 2026-11-17 23:00:00 |
|     5001 |       2 | BK-205 |   2 |      12.50 | placed  | 2026-11-17 10:02:00 |         1 | orders_2026-11-17.csv |       2 | 2026-11-17 23:00:00 |
|     5002 |       1 | BK-101 |   1 |      24.99 | placed  | 2026-11-17 11:40:00 |         1 | orders_2026-11-17.csv |       4 | 2026-11-17 23:00:00 |
|     5002 |       1 | BK-101 |   1 |      24.99 | shipped | 2026-11-18 08:30:00 |         2 | orders_2026-11-18.csv |       1 | 2026-11-18 23:00:00 |
|     5003 |       1 | BK-330 |   3 |       9.99 | placed  | 2026-11-17 15:15:00 |         1 | orders_2026-11-17.csv |       5 | 2026-11-17 23:00:00 |
|     5003 |       1 | BK-330 |   2 |       9.99 | placed  | 2026-11-18 12:00:00 |         2 | orders_2026-11-18.csv |       2 | 2026-11-18 23:00:00 |
|     5004 |       1 | BK-205 |   1 |      12.50 | placed  | 2026-11-18 09:10:00 |         2 | orders_2026-11-18.csv |       3 | 2026-11-18 23:00:00 |
|     5004 |       2 | BK-777 |   1 |      31.00 | placed  | 2026-11-18 09:10:00 |         2 | orders_2026-11-18.csv |       4 | 2026-11-18 23:00:00 |

*(8 rows)*

<!-- /RESULT -->

**(c) A row hash** (common in warehouses: one column to compare, to index, or to
store as `_row_hash`). Build it from a **struct** cast to text, not from `concat_ws`:

```sql
SELECT
    concat_ws('|', 'a', NULL, 'b') = concat_ws('|', 'a', 'b', NULL) AS concat_ws_collides,
    md5(row('a', NULL, 'b')::VARCHAR) = md5(row('a', 'b', NULL)::VARCHAR) AS struct_hash_collides;
```

<!-- RESULT -->

| concat_ws_collides | struct_hash_collides |
|--------------------|----------------------|
| true               | false                |

*(1 row)*

<!-- /RESULT -->

`concat_ws` skips NULLs, so two different rows get the same text. The struct keeps
every position (`('a', NULL, b)`).

```sql
SELECT COUNT(DISTINCT md5(row(order_id, line_no, sku, qty, unit_price, status, updated_at)::VARCHAR))
       AS distinct_row_hashes
FROM bronze.order_lines;
```

<!-- RESULT -->

| distinct_row_hashes |
|--------------------:|
|                   8 |

*(1 row)*

<!-- /RESULT -->

> **Note.** In DuckDB `PARTITION BY COLUMNS(*)` is not allowed ("STAR expression is not
> supported here"): list the business columns, or partition by the row hash.

---

## 4. Duplicates by a composite business key

After 3.3(b) there are still **8** rows for **6** order lines: order 5002 changed status,
order 5003 had its quantity corrected. An order line is identified by **two columns**,
`(order_id, line_no)`: that is the **composite business key**.

### 4.1 Find the keys with more than one version

```sql
SELECT order_id, line_no,
       COUNT(*)                   AS rows_in_bronze,
       COUNT(DISTINCT updated_at) AS versions,
       list_sort(list(DISTINCT status)) AS statuses,
       list_sort(list(DISTINCT qty))    AS quantities
FROM bronze.order_lines
GROUP BY order_id, line_no
HAVING COUNT(*) > 1
ORDER BY order_id, line_no;
```

<!-- RESULT -->

| order_id | line_no | rows_in_bronze | versions | statuses          | quantities |
|---------:|--------:|---------------:|---------:|-------------------|------------|
|     5001 |       2 |              2 |        1 | [placed]          | [2]        |
|     5002 |       1 |              3 |        2 | [placed, shipped] | [1]        |
|     5003 |       1 |              3 |        2 | [placed]          | [2, 3]     |
|     5004 |       1 |              2 |        1 | [placed]          | [1]        |
|     5004 |       2 |              2 |        1 | [placed]          | [1]        |

*(5 rows)*

<!-- /RESULT -->

### 4.2 Keep the newest version: `PARTITION BY` the key, `ORDER BY` the rule

```sql
SELECT *
FROM bronze.order_lines
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY order_id, line_no               -- the composite key
    ORDER BY updated_at DESC,                    -- business rule: newest wins
             _batch_id, _row_no                  -- tie-break: first arrival of that version
) = 1
ORDER BY order_id, line_no;
```

<!-- RESULT -->

| order_id | line_no | sku    | qty | unit_price | status  | updated_at          | _batch_id | _source_file          | _row_no | _ingested_at        |
|---------:|--------:|--------|----:|-----------:|---------|---------------------|----------:|-----------------------|--------:|---------------------|
|     5001 |       1 | BK-101 |   1 |      24.99 | placed  | 2026-11-17 10:02:00 |         1 | orders_2026-11-17.csv |       1 | 2026-11-17 23:00:00 |
|     5001 |       2 | BK-205 |   2 |      12.50 | placed  | 2026-11-17 10:02:00 |         1 | orders_2026-11-17.csv |       2 | 2026-11-17 23:00:00 |
|     5002 |       1 | BK-101 |   1 |      24.99 | shipped | 2026-11-18 08:30:00 |         2 | orders_2026-11-18.csv |       1 | 2026-11-18 23:00:00 |
|     5003 |       1 | BK-330 |   2 |       9.99 | placed  | 2026-11-18 12:00:00 |         2 | orders_2026-11-18.csv |       2 | 2026-11-18 23:00:00 |
|     5004 |       1 | BK-205 |   1 |      12.50 | placed  | 2026-11-18 09:10:00 |         2 | orders_2026-11-18.csv |       3 | 2026-11-18 23:00:00 |
|     5004 |       2 | BK-777 |   1 |      31.00 | placed  | 2026-11-18 09:10:00 |         2 | orders_2026-11-18.csv |       4 | 2026-11-18 23:00:00 |

*(6 rows)*

<!-- /RESULT -->

6 rows, one per order line. Because the key query also removes the exact copies,
in practice **one `ROW_NUMBER()` does both jobs**; section 6 still tells the two
reasons apart for the audit.

### 4.3 Why the tie-break matters

`ORDER BY updated_at DESC` alone is **not** a total order: when two rows share the
newest `updated_at`, DuckDB may return either one, and the lineage of your Silver row
can change from run to run.

```sql
SELECT COUNT(*) AS keys_with_a_tie_at_the_top
FROM (
    SELECT order_id, line_no
    FROM (SELECT *
          FROM bronze.order_lines
          QUALIFY RANK() OVER (PARTITION BY order_id, line_no ORDER BY updated_at DESC) = 1)
    GROUP BY order_id, line_no
    HAVING COUNT(*) > 1
);
```

<!-- RESULT -->

| keys_with_a_tie_at_the_top |
|---------------------------:|
|                          5 |

*(1 row)*

<!-- /RESULT -->

5 of the 6 keys would be decided by chance. Always end the `ORDER BY` with columns
that are **unique per row** (here the lineage id `_batch_id, _row_no`).

### 4.4 The same result, two other ways (DuckDB)

`DISTINCT ON` keeps the first row per key in the `ORDER BY` order:

```sql
SELECT COUNT(*) AS rows_kept
FROM (
    SELECT DISTINCT ON (order_id, line_no) *
    FROM bronze.order_lines
    ORDER BY order_id, line_no, updated_at DESC, _batch_id, _row_no
);
```

<!-- RESULT -->

| rows_kept |
|----------:|
|         6 |

*(1 row)*

<!-- /RESULT -->

`arg_max(column, ordering)` picks each column's value from the newest row:

```sql
SELECT order_id, line_no,
       arg_max(status, updated_at) AS status,
       arg_max(qty,    updated_at) AS qty
FROM bronze.order_lines
GROUP BY order_id, line_no
ORDER BY order_id, line_no;
```

<!-- RESULT -->

| order_id | line_no | status  | qty |
|---------:|--------:|---------|----:|
|     5001 |       1 | placed  |   1 |
|     5001 |       2 | placed  |   2 |
|     5002 |       1 | shipped |   1 |
|     5003 |       1 | placed  |   2 |
|     5004 |       1 | placed  |   1 |
|     5004 |       2 | placed  |   1 |

*(6 rows)*

<!-- /RESULT -->

`ROW_NUMBER()` stays the most portable (PostgreSQL, Snowflake, BigQuery, Spark SQL,
SQL Server) and the easiest to audit, because you can **look at `rn`** before filtering.

---

## 5. Keys that need standardizing first (customers)

Customers have no shared id across systems: the CRM says `C-17`, the web shop says
`W-903`. The business key is built from **several columns**:
`(first_name, last_name, birth_date)`, compared **after standardizing** them.

```sql
CREATE OR REPLACE TABLE bronze.customers AS
SELECT * FROM (VALUES
    ('crm', 'C-17',  'Ana',    'Lopez',  DATE '1990-04-12', 'ana.lopez@example.com',   TIMESTAMP '2026-10-01 09:00:00'),
    ('web', 'W-903', ' ana ',  'LOPEZ',  DATE '1990-04-12', 'Ana.Lopez@Example.com ',  TIMESTAMP '2026-11-02 14:30:00'),
    ('crm', 'C-18',  'Ben',    'Ng',     DATE '1985-01-30', 'ben@example.com',         TIMESTAMP '2026-09-15 10:00:00'),
    ('web', 'W-904', 'Ben',    'Ng',     DATE '1992-07-08', 'ben.ng@example.com',      TIMESTAMP '2026-11-05 18:45:00'),
    ('crm', 'C-19',  'Chloe',  'Martin', NULL,              'c.martin@example.com',    TIMESTAMP '2026-08-20 11:00:00'),
    ('web', 'W-905', 'Chloe',  'Martin', NULL,              'chloe@example.com',       TIMESTAMP '2026-11-06 08:15:00')
) AS t(source, source_id, first_name, last_name, birth_date, email, updated_at);

SELECT COUNT(DISTINCT (first_name, last_name, birth_date))                      AS raw_keys,
       COUNT(DISTINCT (lower(trim(first_name)), lower(trim(last_name)), birth_date)) AS standardized_keys
FROM bronze.customers;
```

<!-- RESULT -->

| raw_keys | standardized_keys |
|---------:|------------------:|
|        5 |                 4 |

*(1 row)*

<!-- /RESULT -->

The raw key misses that `' ana ' / 'LOPEZ'` is Ana Lopez. Two more lessons hide here:

* **Ben Ng ×2** have different birth dates: same name, **different people**. Keep both.
  (A key on the name alone would wrongly merge them.)
* **Chloe Martin ×2** have **no birth date**. `PARTITION BY` (and `DISTINCT`) treat
  NULL = NULL, so a NULL key part would **merge them silently**, although their e-mails differ.
  Rule: a key with a NULL part is **not** deduplicated automatically; it is **flagged** for review.

```sql
CREATE OR REPLACE TABLE silver.customers AS
WITH std AS (
    SELECT *,
           lower(trim(first_name))  AS first_name_std,
           lower(trim(last_name))   AS last_name_std,
           lower(trim(email))       AS email_std,
           birth_date IS NULL       AS needs_review
    FROM bronze.customers
)
SELECT *,
       COUNT(*) OVER w                        AS records_merged,
       list(source_id) OVER w                 AS source_ids     -- crosswalk: which source records became this one
FROM std
WINDOW w AS (
    PARTITION BY first_name_std, last_name_std, birth_date,
                 CASE WHEN needs_review THEN source_id END       -- NULL key part: never merged
)
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY first_name_std, last_name_std, birth_date,
                 CASE WHEN needs_review THEN source_id END
    ORDER BY updated_at DESC, source, source_id                  -- newest record wins, then a tie-break
) = 1;

SELECT source_id, first_name_std, last_name_std, birth_date, email_std, needs_review,
       records_merged, list_sort(source_ids) AS source_ids
FROM silver.customers
ORDER BY last_name_std, first_name_std, source_id;
```

<!-- RESULT -->

| source_id | first_name_std | last_name_std | birth_date | email_std             | needs_review | records_merged | source_ids    |
|-----------|----------------|---------------|------------|-----------------------|--------------|---------------:|---------------|
| W-903     | ana            | lopez         | 1990-04-12 | ana.lopez@example.com | false        |              2 | [C-17, W-903] |
| C-19      | chloe          | martin        | NULL       | c.martin@example.com  | true         |              1 | [C-19]        |
| W-905     | chloe          | martin        | NULL       | chloe@example.com     | true         |              1 | [W-905]       |
| C-18      | ben            | ng            | 1985-01-30 | ben@example.com       | false        |              1 | [C-18]        |
| W-904     | ben            | ng            | 1992-07-08 | ben.ng@example.com    | false        |              1 | [W-904]       |

*(5 rows)*

<!-- /RESULT -->

6 source records → 5 customers. Ana's newest record (`W-903`, from the web shop) survives with her standardized name and e-mail,
and `source_ids` remembers that `C-17` is the same person (a **crosswalk**: Gold facts
from the CRM can still find her). Which **value** survives (newest record, most complete
record, CRM wins for names…) is a **business rule**: write it down.

---

## 6. Never just delete: keep the removed rows and reconcile

A Silver table that is "smaller than Bronze" proves nothing. Keep every removed row
in a side table with the **reason**, then check that nothing was lost:
**Bronze = Silver + exact copies + older versions**.

```sql
CREATE OR REPLACE TABLE silver.order_lines AS
SELECT *
FROM bronze.order_lines
QUALIFY ROW_NUMBER() OVER (
    PARTITION BY order_id, line_no
    ORDER BY updated_at DESC, _batch_id, _row_no
) = 1;

CREATE OR REPLACE TABLE silver.order_lines_removed AS
WITH copies AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY order_id, line_no, sku, qty, unit_price, status, updated_at
               ORDER BY _batch_id, _row_no) AS copy_no
    FROM bronze.order_lines
),
versions AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY order_id, line_no
               ORDER BY updated_at DESC, _batch_id, _row_no) AS version_no
    FROM copies
    WHERE copy_no = 1
)
SELECT * EXCLUDE (copy_no), 'exact copy' AS removed_reason
FROM copies   WHERE copy_no > 1
UNION ALL BY NAME
SELECT * EXCLUDE (copy_no, version_no), 'older version' AS removed_reason
FROM versions WHERE version_no > 1;

SELECT removed_reason, COUNT(*) AS rows_removed
FROM silver.order_lines_removed
GROUP BY removed_reason
ORDER BY removed_reason;
```

<!-- RESULT -->

| removed_reason | rows_removed |
|----------------|-------------:|
| exact copy     |            5 |
| older version  |            2 |

*(2 rows)*

<!-- /RESULT -->

```sql
SELECT b.n AS bronze_rows, s.n AS silver_rows, r.n AS removed_rows,
       b.n = s.n + r.n AS reconciled
FROM (SELECT COUNT(*) AS n FROM bronze.order_lines)         AS b,
     (SELECT COUNT(*) AS n FROM silver.order_lines)         AS s,
     (SELECT COUNT(*) AS n FROM silver.order_lines_removed) AS r;
```

<!-- RESULT -->

| bronze_rows | silver_rows | removed_rows | reconciled |
|------------:|------------:|-------------:|------------|
|          13 |           6 |            7 | true       |

*(1 row)*

<!-- /RESULT -->

Why keep the **older versions**? They are not junk: they are the **history** of the order
line (placed → shipped, qty 3 → 2). A warehouse that needs "what did we know on Nov 17?"
keeps them (see [`slowly_changing_dimensions`](../slowly_changing_dimensions/)).

What the business sees: revenue with and without deduplication.

```sql
SELECT b.revenue AS revenue_from_bronze, s.revenue AS revenue_from_silver,
       b.revenue - s.revenue AS overstated_by
FROM (SELECT SUM(qty * unit_price) AS revenue FROM bronze.order_lines) AS b,
     (SELECT SUM(qty * unit_price) AS revenue FROM silver.order_lines) AS s;
```

<!-- RESULT -->

| revenue_from_bronze | revenue_from_silver | overstated_by |
|--------------------:|--------------------:|--------------:|
|              306.89 |              138.46 |        168.43 |

*(1 row)*

<!-- /RESULT -->

Without deduplication every Gold revenue number built on these order lines would be more than
double the truth (306.89 instead of 138.46).

---

## 7. Incremental loads: dedup the batch before `MERGE`

The next morning, batch 4 brings two rows: order 5004 line 2 was shipped (and the
export printed it **twice**), and order 5005 is new.

```sql
CREATE OR REPLACE TABLE bronze.batch_4 AS
SELECT * FROM (VALUES
    (5004, 2, 'BK-777', 1, 31.00, 'shipped', TIMESTAMP '2026-11-19 09:00:00', 4, 'orders_2026-11-19.csv', 1, TIMESTAMP '2026-11-19 23:00:00'),
    (5004, 2, 'BK-777', 1, 31.00, 'shipped', TIMESTAMP '2026-11-19 09:00:00', 4, 'orders_2026-11-19.csv', 2, TIMESTAMP '2026-11-19 23:00:00'),
    (5005, 1, 'BK-101', 2, 24.99, 'placed',  TIMESTAMP '2026-11-19 16:20:00', 4, 'orders_2026-11-19.csv', 3, TIMESTAMP '2026-11-19 23:00:00')
) AS t(order_id, line_no, sku, qty, unit_price, status, updated_at, _batch_id, _source_file, _row_no, _ingested_at);
```

`MERGE` the raw batch, and DuckDB refuses: two source rows want to update the same target row.

```sql
MERGE INTO silver.order_lines AS t
USING bronze.batch_4 AS s
ON t.order_id = s.order_id AND t.line_no = s.line_no
WHEN MATCHED THEN UPDATE
WHEN NOT MATCHED THEN INSERT;
```

<!-- ERROR -->

```text
Invalid Input Error: MERGE INTO command cannot affect the same target row more than once. A target row matched more than one source row; ensure the source rows are deduplicated or the ON condition is unique.
```

<!-- /ERROR -->

Dedup the batch first (same rule as above), and only update when the incoming
version is **newer**, so a late, older file can never overwrite fresher data:

```sql
MERGE INTO silver.order_lines AS t
USING (
    SELECT * FROM bronze.batch_4
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY order_id, line_no
        ORDER BY updated_at DESC, _batch_id, _row_no) = 1
) AS s
ON t.order_id = s.order_id AND t.line_no = s.line_no
WHEN MATCHED AND s.updated_at > t.updated_at THEN UPDATE
WHEN NOT MATCHED THEN INSERT;

SELECT COUNT(*) AS silver_rows,
       COUNT(DISTINCT (order_id, line_no)) AS distinct_keys
FROM silver.order_lines;
```

<!-- RESULT -->

| silver_rows | distinct_keys |
|------------:|--------------:|
|           7 |             7 |

*(1 row)*

<!-- /RESULT -->

6 + 1 new order line = 7 rows, still one per key; line 5004/2 now says `shipped` (batch 4).

**Idempotent:** running the same `MERGE` again changes nothing (same rows, no newer
versions). A re-sent file is harmless:

```sql
MERGE INTO silver.order_lines AS t
USING (
    SELECT * FROM bronze.batch_4
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY order_id, line_no
        ORDER BY updated_at DESC, _batch_id, _row_no) = 1
) AS s
ON t.order_id = s.order_id AND t.line_no = s.line_no
WHEN MATCHED AND s.updated_at > t.updated_at THEN UPDATE
WHEN NOT MATCHED THEN INSERT;

SELECT order_id, line_no, status, updated_at, _batch_id
FROM silver.order_lines
WHERE order_id >= 5004
ORDER BY order_id, line_no;
```

<!-- RESULT -->

| order_id | line_no | status  | updated_at          | _batch_id |
|---------:|--------:|---------|---------------------|----------:|
|     5004 |       1 | placed  | 2026-11-18 09:10:00 |         2 |
|     5004 |       2 | shipped | 2026-11-19 09:00:00 |         4 |
|     5005 |       1 | placed  | 2026-11-19 16:20:00 |         4 |

*(3 rows)*

<!-- /RESULT -->

---

## 8. Cheat sheet

| Goal | Pattern |
|---|---|
| Profile | `COUNT(*)` vs distinct contents vs `COUNT(DISTINCT (k1, k2))` |
| Show exact copies | `SELECT * EXCLUDE (<lineage>), COUNT(*) … GROUP BY ALL HAVING COUNT(*) > 1` |
| Remove exact copies, keep lineage | `QUALIFY ROW_NUMBER() OVER (PARTITION BY <all business cols> ORDER BY _batch_id, _row_no) = 1` |
| One row per composite key | `QUALIFY ROW_NUMBER() OVER (PARTITION BY k1, k2 ORDER BY updated_at DESC, <unique tie-break>) = 1` |
| Portable (no `QUALIFY`) | CTE with `ROW_NUMBER() … AS rn`, then `SELECT * EXCLUDE (rn) … WHERE rn = 1` |
| DuckDB shortcuts | `DISTINCT ON (k1, k2) … ORDER BY k1, k2, …` · `arg_max(col, updated_at)` |
| Row hash | `md5(row(c1, c2, …)::VARCHAR)`, never `concat_ws` (skips NULLs) |
| Keys from text | standardize first: `lower(trim(x))`; NULL key part → flag, don't merge |
| Audit | removed rows + `removed_reason` table; check Bronze = Silver + removed |
| Incremental | dedup the batch, then `MERGE … WHEN MATCHED AND s.updated_at > t.updated_at` |

**Rules of thumb**

1. **Decide the key with the business**, write it down (`(order_id, line_no)`; customers:
   standardized name + birth date).
2. Compare **business columns**, never lineage columns.
3. Every `ORDER BY` in a dedup window ends with a **unique** tie-break.
4. **Count** what you remove, keep it, and reconcile.
5. Dedup **every batch** before it touches Silver; make the load **idempotent**.
