import marimo

__generated_with = "0.25.2"
app = marimo.App(width="medium")


@app.cell
def _():
    import duckdb
    import marimo as mo
    import matplotlib.pyplot as plt

    return duckdb, mo, plt


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Deduplication in a Data Warehouse

    > *Monday, 9 a.m. The sales dashboard says last week's book revenue more than
    > doubled. Nobody sold more books: a file was loaded twice.*

    A **duplicate** is the **same real thing sent twice**. Deduplication is the
    Bronze → Silver step that makes every real-world thing (an order line, a customer)
    appear **once**, and that **counts** what it removed.

    **What you will learn**

    1. Why `SELECT DISTINCT *` finds nothing in a Bronze table (lineage columns).
    2. How to find and remove **exact duplicate rows**, and keep their lineage.
    3. How to dedup by a **composite business key** (several columns) with
       `ROW_NUMBER() OVER (PARTITION BY … ORDER BY …)` and `QUALIFY`.
    4. Why every dedup needs a **unique tie-break**, and what goes wrong without one.
    5. Keys built from text: **standardize** first; a **NULL** key part is never merged.
    6. **Audit + reconcile**: Bronze = Silver + removed rows.
    7. **Incremental loads**: dedup the batch before `MERGE`, and make the load idempotent.

    Companion page (same data): `deduplicating_rows_using_row_number.md`.
    Everything runs in an in-memory DuckDB; nothing is written to disk.
    """)
    return


@app.cell
def _(duckdb, mo):
    con = duckdb.connect()  # in-memory: nothing is written to disk

    def run(sql):
        """Run SQL and show the result of the last statement, or show the error."""
        try:
            return con.execute(sql).df()
        except duckdb.Error as e:
            return mo.callout(mo.md(f"**{type(e).__name__}**\n\n```text\n{e}\n```"), kind="danger")

    def scalar(sql):
        """Return the first value of the first row (DuckDB 2.0: fetchall, not fetchone)."""
        rows = con.execute(sql).fetchall()
        return rows[0][0] if rows else None

    return con, run, scalar


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1. The Bronze table

    An online bookshop exports its order lines once a day. Bronze keeps them **as received**
    plus **lineage** columns, so every row can be traced to its file and line:

    | Column | Meaning |
    |---|---|
    | `_batch_id` | Which load brought the row (1, 2, 3 …) |
    | `_source_file` | The file name |
    | `_row_no` | Line number inside the file |
    | `_ingested_at` | When we loaded it |

    Three batches were loaded. Look for the problems before reading on:

    * batch 1 prints one line **twice** (an export bug);
    * batch 2 brings an **update** (order 5002 shipped) and a **correction** (order 5003: qty 3 → 2);
    * batch 3 is batch 2's file **re-sent** the next morning.
    """)
    return


@app.cell
def _(con):
    con.execute("""
        CREATE SCHEMA IF NOT EXISTS bronze;
        CREATE SCHEMA IF NOT EXISTS silver;

        CREATE OR REPLACE TABLE bronze.order_lines (
            order_id INTEGER, line_no INTEGER, sku VARCHAR, qty INTEGER,
            unit_price DECIMAL(8, 2), status VARCHAR, updated_at TIMESTAMP,
            _batch_id INTEGER, _source_file VARCHAR, _row_no INTEGER, _ingested_at TIMESTAMP
        );

        INSERT INTO bronze.order_lines VALUES
            (5001, 1, 'BK-101', 1, 24.99, 'placed',  '2026-11-17 10:02:00', 1, 'orders_2026-11-17.csv', 1, '2026-11-17 23:00:00'),
            (5001, 2, 'BK-205', 2, 12.50, 'placed',  '2026-11-17 10:02:00', 1, 'orders_2026-11-17.csv', 2, '2026-11-17 23:00:00'),
            (5001, 2, 'BK-205', 2, 12.50, 'placed',  '2026-11-17 10:02:00', 1, 'orders_2026-11-17.csv', 3, '2026-11-17 23:00:00'),
            (5002, 1, 'BK-101', 1, 24.99, 'placed',  '2026-11-17 11:40:00', 1, 'orders_2026-11-17.csv', 4, '2026-11-17 23:00:00'),
            (5003, 1, 'BK-330', 3,  9.99, 'placed',  '2026-11-17 15:15:00', 1, 'orders_2026-11-17.csv', 5, '2026-11-17 23:00:00'),
            (5002, 1, 'BK-101', 1, 24.99, 'shipped', '2026-11-18 08:30:00', 2, 'orders_2026-11-18.csv', 1, '2026-11-18 23:00:00'),
            (5003, 1, 'BK-330', 2,  9.99, 'placed',  '2026-11-18 12:00:00', 2, 'orders_2026-11-18.csv', 2, '2026-11-18 23:00:00'),
            (5004, 1, 'BK-205', 1, 12.50, 'placed',  '2026-11-18 09:10:00', 2, 'orders_2026-11-18.csv', 3, '2026-11-18 23:00:00'),
            (5004, 2, 'BK-777', 1, 31.00, 'placed',  '2026-11-18 09:10:00', 2, 'orders_2026-11-18.csv', 4, '2026-11-18 23:00:00'),
            (5002, 1, 'BK-101', 1, 24.99, 'shipped', '2026-11-18 08:30:00', 3, 'orders_2026-11-18.csv', 1, '2026-11-19 06:15:00'),
            (5003, 1, 'BK-330', 2,  9.99, 'placed',  '2026-11-18 12:00:00', 3, 'orders_2026-11-18.csv', 2, '2026-11-19 06:15:00'),
            (5004, 1, 'BK-205', 1, 12.50, 'placed',  '2026-11-18 09:10:00', 3, 'orders_2026-11-18.csv', 3, '2026-11-19 06:15:00'),
            (5004, 2, 'BK-777', 1, 31.00, 'placed',  '2026-11-18 09:10:00', 3, 'orders_2026-11-18.csv', 4, '2026-11-19 06:15:00');
    """).fetchall()

    BUSINESS_COLS = "order_id, line_no, sku, qty, unit_price, status, updated_at"
    LINEAGE_COLS = "_batch_id, _source_file, _row_no, _ingested_at"

    schemas_ready = True  # later cells take this so they run after this one

    con.execute("SELECT * FROM bronze.order_lines ORDER BY _batch_id, _row_no").df()
    return BUSINESS_COLS, LINEAGE_COLS, schemas_ready


@app.cell(hide_code=True)
def _(LINEAGE_COLS, mo, scalar):
    # Profile before fixing anything
    n_bronze = scalar("SELECT COUNT(*) FROM bronze.order_lines")
    n_contents = scalar(f"SELECT COUNT(*) FROM (SELECT DISTINCT * EXCLUDE ({LINEAGE_COLS}) FROM bronze.order_lines)")
    n_keys = scalar("SELECT COUNT(DISTINCT (order_id, line_no)) FROM bronze.order_lines")

    mo.vstack([
        mo.md("## 2. Profile first: three numbers tell the whole story"),
        mo.hstack([
            mo.stat(value=str(n_bronze), label="rows in Bronze"),
            mo.stat(value=str(n_contents), label="distinct contents"),
            mo.stat(value=str(n_keys), label="distinct order lines"),
        ], justify="start", gap=2),
        mo.md(f"""
    * {n_bronze} − {n_contents} = **{n_bronze - n_contents} exact copies** (same content, sent again).
    * {n_contents} − {n_keys} = **{n_contents - n_keys} older versions** (same order line, changed later).
    * So Silver should hold **{n_keys} rows**: one per order line.
    """),
    ])
    return n_bronze, n_contents, n_keys


@app.cell
def _(mo, n_bronze, scalar):
    _n = scalar("SELECT COUNT(*) FROM (SELECT DISTINCT * FROM bronze.order_lines)")
    mo.vstack([
        mo.md("## 3. Exact duplicates\n\n### 3.1 The lineage trap\n\n`SELECT DISTINCT *` compares **all** columns, lineage included:"),
        mo.callout(mo.md(
            f"`SELECT DISTINCT *` keeps **{_n} of {n_bronze}** rows: nothing removed. "
            "Every Bronze row has its own `_batch_id` / `_row_no`, so no two rows are equal. "
            "**Compare business columns only.**"), kind="warn"),
    ])
    return


@app.cell
def _(LINEAGE_COLS, mo, run):
    mo.vstack([
        mo.md("""### 3.2 See the copies before you remove them

    `* EXCLUDE (<lineage>)` + `GROUP BY ALL` groups on every business column;
    `list(...)` shows where each copy came from (`batch:row`)."""),
        run(f"""
            SELECT * EXCLUDE ({LINEAGE_COLS}),
                   COUNT(*) AS copies,
                   list(_batch_id || ':' || _row_no ORDER BY _batch_id, _row_no) AS lineage
            FROM bronze.order_lines
            GROUP BY ALL
            HAVING COUNT(*) > 1
            ORDER BY order_id, line_no
        """),
    ])
    return


@app.cell
def _(BUSINESS_COLS, mo, run):
    mo.vstack([
        mo.md(f"""### 3.3 Number the copies with `ROW_NUMBER()`

    `PARTITION BY` **every business column** puts identical rows in one window;
    `ORDER BY _batch_id, _row_no` gives the **first arrival** `copy_no = 1`.
    Always **look at the numbers** before you filter:

    ```sql
    ROW_NUMBER() OVER (PARTITION BY {BUSINESS_COLS}
                       ORDER BY _batch_id, _row_no) AS copy_no
    ```"""),
        run(f"""
            SELECT order_id, line_no, status, qty, updated_at, _batch_id, _row_no,
                   ROW_NUMBER() OVER (PARTITION BY {BUSINESS_COLS}
                                      ORDER BY _batch_id, _row_no) AS copy_no
            FROM bronze.order_lines
            ORDER BY order_id, line_no, updated_at, copy_no
        """),
    ])
    return


@app.cell
def _(BUSINESS_COLS, mo, n_contents, scalar):
    _kept = scalar(f"""
        SELECT COUNT(*) FROM (
            SELECT * FROM bronze.order_lines
            QUALIFY ROW_NUMBER() OVER (PARTITION BY {BUSINESS_COLS} ORDER BY _batch_id, _row_no) = 1)
    """)
    _collide_ws = scalar("SELECT concat_ws('|', 'a', NULL, 'b') = concat_ws('|', 'a', 'b', NULL)")
    _collide_struct = scalar("SELECT md5(row('a', NULL, 'b')::VARCHAR) = md5(row('a', 'b', NULL)::VARCHAR)")
    _hashes = scalar(f"SELECT COUNT(DISTINCT md5(row({BUSINESS_COLS})::VARCHAR)) FROM bronze.order_lines")

    mo.md(f"""
    Keep `copy_no = 1` with `QUALIFY` → **{_kept} rows** (= the {n_contents} distinct contents),
    each still carrying its lineage. `SELECT DISTINCT` on the business columns gives the same
    {n_contents} rows, but you lose *which file* each row came from.

    ### 3.4 Row hashes: one column to compare

    Warehouses often store a `_row_hash` of the business columns. Build it from a **struct**,
    never from `concat_ws`, which skips NULLs:

    | Test | Collides? |
    |---|---|
    | `concat_ws('|','a',NULL,'b') = concat_ws('|','a','b',NULL)` | **{_collide_ws}** ❌ |
    | `md5(row('a',NULL,'b')::VARCHAR) = md5(row('a','b',NULL)::VARCHAR)` | **{_collide_struct}** ✅ |

    `md5(row({BUSINESS_COLS})::VARCHAR)` gives **{_hashes}** distinct hashes, the same {n_contents}.
    (DuckDB does not allow `PARTITION BY COLUMNS(*)`: list the columns, or partition by the hash.)
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 4. Duplicates by a composite business key

    An order line is identified by **two columns**: `(order_id, line_no)`.
    That is the **composite business key**. Several rows with the same key are
    **versions** of one order line; the business rule says **the newest wins**:

    ```sql
    SELECT *
    FROM bronze.order_lines
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY order_id, line_no        -- the composite key
        ORDER BY updated_at DESC,             -- business rule: newest wins
                 _batch_id, _row_no           -- tie-break: unique per row
    ) = 1;
    ```

    One `ROW_NUMBER()` on the key removes the exact copies **and** the older versions.
    Below, `rn` is shown for every row first; the rows with `rn = 1` are the Silver rows.
    """)
    return


@app.cell
def _(mo, n_keys, run):
    mo.vstack([
        run("""
            SELECT order_id, line_no, status, qty, updated_at, _batch_id, _row_no,
                   ROW_NUMBER() OVER (PARTITION BY order_id, line_no
                                      ORDER BY updated_at DESC, _batch_id, _row_no) AS rn
            FROM bronze.order_lines
            ORDER BY order_id, line_no, rn
        """),
        mo.md(f"`rn = 1` → **{n_keys} rows**, one per order line: 5002 is `shipped`, 5003 has qty 2."),
    ])
    return


@app.cell(hide_code=True)
def _(mo):
    key_cols = mo.ui.multiselect(
        options=["order_id", "line_no", "sku", "qty", "status", "updated_at"],
        value=["order_id", "line_no"],
        label="Key columns (PARTITION BY)",
    )
    tie_break = mo.ui.checkbox(value=True, label="Add the tie-break `_batch_id, _row_no`")
    mo.vstack([
        mo.md("""### 4.1 🧪 Try it: what is the key?

    Choosing the key is a **business decision**. Change it and watch what survives.
    Try: only `order_id` · `order_id, line_no, status` · `order_id, line_no, qty` · nothing."""),
        mo.hstack([key_cols, tie_break], justify="start", gap=2),
    ])
    return key_cols, tie_break


@app.cell
def _(con, key_cols, mo, n_keys, tie_break):
    _part = ", ".join(key_cols.value)
    _order = "updated_at DESC" + (", _batch_id, _row_no" if tie_break.value else "")
    _over = f"OVER ({'PARTITION BY ' + _part if _part else ''} ORDER BY {_order})"
    _sql = f"""SELECT order_id, line_no, sku, qty, status, updated_at, _batch_id, _row_no
    FROM bronze.order_lines
    QUALIFY ROW_NUMBER() {_over} = 1
    ORDER BY order_id, line_no"""
    _df = con.execute(_sql).df()
    _ties = con.execute(f"""
        SELECT COUNT(*) FROM (
            SELECT {_part if _part else '1 AS everything'} FROM (SELECT * FROM bronze.order_lines
                           QUALIFY RANK() OVER ({'PARTITION BY ' + _part if _part else ''}
                                                ORDER BY updated_at DESC) = 1)
            GROUP BY ALL HAVING COUNT(*) > 1)
    """).fetchall() if not tie_break.value else [(0,)]
    _ties = _ties[0][0] if _ties else 0

    if len(_df) < n_keys:
        _verdict = mo.callout(mo.md(f"**{len(_df)} rows: too few.** Real order lines were merged: the key is too coarse, revenue is lost."), kind="danger")
    elif len(_df) > n_keys:
        _verdict = mo.callout(mo.md(f"**{len(_df)} rows: too many.** Older versions survived as separate rows: the key contains a column that *changes*."), kind="warn")
    else:
        _verdict = mo.callout(mo.md(f"**{len(_df)} rows: one per order line.** ✅"), kind="success")

    _tie_note = (mo.callout(mo.md(f"Without the tie-break, the newest `updated_at` is tied in **{_ties}** "
                                  "window(s): which copy (and which lineage) survives is left to chance."), kind="warn")
                 if not tie_break.value and _ties else mo.md(""))

    mo.vstack([mo.md(f"```sql\n{_sql}\n```"), _verdict, _tie_note, _df])
    return


@app.cell
def _(mo, n_keys, run, scalar):
    _tied = scalar("""
        SELECT COUNT(*) FROM (
            SELECT order_id, line_no
            FROM (SELECT * FROM bronze.order_lines
                  QUALIFY RANK() OVER (PARTITION BY order_id, line_no ORDER BY updated_at DESC) = 1)
            GROUP BY order_id, line_no
            HAVING COUNT(*) > 1)
    """)
    mo.vstack([
        mo.md(f"""### 4.2 Why the tie-break is not optional

    With `ORDER BY updated_at DESC` alone, **{_tied} of the {n_keys}** keys have two rows
    sharing the newest timestamp (a copy and its re-send). `ROW_NUMBER()` must still pick one,
    and SQL does not promise which. End every dedup `ORDER BY` with columns that are
    **unique per row**.

    ### 4.3 Two DuckDB shortcuts, same answer

    `DISTINCT ON (key)` keeps the first row per key in `ORDER BY` order;
    `arg_max(col, updated_at)` takes each value from the newest row:"""),
        run("""
            SELECT d.order_id, d.line_no, d.status AS distinct_on_status, a.status AS arg_max_status,
                   d.qty AS distinct_on_qty, a.qty AS arg_max_qty
            FROM (SELECT DISTINCT ON (order_id, line_no) *
                  FROM bronze.order_lines
                  ORDER BY order_id, line_no, updated_at DESC, _batch_id, _row_no) AS d
            JOIN (SELECT order_id, line_no,
                         arg_max(status, updated_at) AS status, arg_max(qty, updated_at) AS qty
                  FROM bronze.order_lines GROUP BY ALL) AS a
              USING (order_id, line_no)
            ORDER BY order_id, line_no
        """),
        mo.md("`ROW_NUMBER()` stays the portable choice (PostgreSQL, Snowflake, BigQuery, Spark SQL, "
              "SQL Server; without `QUALIFY`: a CTE with `rn`, then `WHERE rn = 1`)."),
    ])
    return


@app.cell
def _(con, mo, run, scalar, schemas_ready):
    assert schemas_ready
    con.execute("""
        CREATE OR REPLACE TABLE bronze.customers AS
        SELECT * FROM (VALUES
            ('crm', 'C-17',  'Ana',   'Lopez',  DATE '1990-04-12', 'ana.lopez@example.com',  TIMESTAMP '2026-10-01 09:00:00'),
            ('web', 'W-903', ' ana ', 'LOPEZ',  DATE '1990-04-12', 'Ana.Lopez@Example.com ', TIMESTAMP '2026-11-02 14:30:00'),
            ('crm', 'C-18',  'Ben',   'Ng',     DATE '1985-01-30', 'ben@example.com',        TIMESTAMP '2026-09-15 10:00:00'),
            ('web', 'W-904', 'Ben',   'Ng',     DATE '1992-07-08', 'ben.ng@example.com',     TIMESTAMP '2026-11-05 18:45:00'),
            ('crm', 'C-19',  'Chloe', 'Martin', NULL,              'c.martin@example.com',   TIMESTAMP '2026-08-20 11:00:00'),
            ('web', 'W-905', 'Chloe', 'Martin', NULL,              'chloe@example.com',      TIMESTAMP '2026-11-06 08:15:00')
        ) AS t(source, source_id, first_name, last_name, birth_date, email, updated_at)
    """).fetchall()
    _raw = scalar("SELECT COUNT(DISTINCT (first_name, last_name, birth_date)) FROM bronze.customers")
    _std = scalar("SELECT COUNT(DISTINCT (lower(trim(first_name)), lower(trim(last_name)), birth_date)) FROM bronze.customers")
    _naive = scalar("""SELECT COUNT(*) FROM (SELECT DISTINCT lower(trim(first_name)), lower(trim(last_name)), birth_date
                                         FROM bronze.customers)""")
    _n_cust = scalar("SELECT COUNT(*) FROM bronze.customers")
    customers_ready = True
    mo.vstack([
        mo.md(f"""## 5. Keys built from text: standardize first

    Two systems, no shared customer id (CRM `C-17`, web shop `W-903`). The key is built from
    **three columns**: `(first_name, last_name, birth_date)`."""),
        run("SELECT * FROM bronze.customers ORDER BY last_name, source_id"),
        mo.md(f"""
    | Key | Distinct keys in {_n_cust} records |
    |---|---|
    | raw `(first_name, last_name, birth_date)` | {_raw} |
    | standardized `(lower(trim(first_name)), lower(trim(last_name)), birth_date)` | {_std} |

    * The raw key misses that `' ana ' / 'LOPEZ'` is Ana Lopez.
    * **Ben Ng** ×2 have different birth dates: same name, **different people**. The birth date saves them.
    * **Chloe Martin** ×2 have **no birth date**. `DISTINCT` and `PARTITION BY` treat NULL = NULL, so a plain
      dedup keeps only **{_naive}** customers and merges the two Chloes silently, although their e-mails differ.
    """),
    ])
    return (customers_ready,)


@app.cell
def _(customers_ready, mo, run, scalar):
    assert customers_ready
    _silver = run("""
        CREATE OR REPLACE TABLE silver.customers AS
        WITH std AS (
            SELECT *,
                   lower(trim(first_name)) AS first_name_std,
                   lower(trim(last_name))  AS last_name_std,
                   lower(trim(email))      AS email_std,
                   birth_date IS NULL      AS needs_review
            FROM bronze.customers
        )
        SELECT *,
               COUNT(*) OVER w        AS records_merged,
               list(source_id) OVER w AS source_ids          -- crosswalk
        FROM std
        WINDOW w AS (PARTITION BY first_name_std, last_name_std, birth_date,
                                  CASE WHEN needs_review THEN source_id END)
        QUALIFY ROW_NUMBER() OVER (
            PARTITION BY first_name_std, last_name_std, birth_date,
                         CASE WHEN needs_review THEN source_id END   -- NULL key part: never merged
            ORDER BY updated_at DESC, source, source_id              -- newest wins + tie-break
        ) = 1;

        SELECT source_id, first_name_std, last_name_std, birth_date, email_std,
               needs_review, records_merged, list_sort(source_ids) AS source_ids
        FROM silver.customers
        ORDER BY last_name_std, first_name_std, source_id
    """)
    _n_in = scalar("SELECT COUNT(*) FROM bronze.customers")
    _n_out = scalar("SELECT COUNT(*) FROM silver.customers")
    _n_review = scalar("SELECT COUNT(*) FROM silver.customers WHERE needs_review")
    mo.vstack([
        mo.md("""### 5.1 The Silver customer table

    Three ideas in one query: **standardize** the key, **flag** (don't merge) a key with a NULL part
    (the `CASE` gives each such record its own window), and keep a **crosswalk** (`source_ids`)
    so facts from either system can find the surviving customer."""),
        _silver,
        mo.md(f"**{_n_in} records → {_n_out} customers**, {_n_review} flagged `needs_review` for a human. "
              "Which *value* survives (newest record, most complete record, CRM wins for names …) is a "
              "business rule: write it down."),
    ])
    return


@app.cell
def _(BUSINESS_COLS, con, mo, run):
    con.execute(f"""
        CREATE OR REPLACE TABLE silver.order_lines AS
        SELECT * FROM bronze.order_lines
        QUALIFY ROW_NUMBER() OVER (PARTITION BY order_id, line_no
                                   ORDER BY updated_at DESC, _batch_id, _row_no) = 1;

        CREATE OR REPLACE TABLE silver.order_lines_removed AS
        WITH copies AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY {BUSINESS_COLS}
                                         ORDER BY _batch_id, _row_no) AS copy_no
            FROM bronze.order_lines
        ),
        versions AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id, line_no
                                         ORDER BY updated_at DESC, _batch_id, _row_no) AS version_no
            FROM copies WHERE copy_no = 1
        )
        SELECT * EXCLUDE (copy_no), 'exact copy' AS removed_reason FROM copies WHERE copy_no > 1
        UNION ALL BY NAME
        SELECT * EXCLUDE (copy_no, version_no), 'older version' AS removed_reason FROM versions WHERE version_no > 1;
    """).fetchall()
    silver_ready = True
    mo.vstack([
        mo.md("""## 6. Never just delete: keep what you removed

    Silver gets one row per key; every removed row goes to `silver.order_lines_removed`
    with a **reason**. Older versions are not junk: they are the **history** of the order line
    (placed → shipped, qty 3 → 2), which a slowly changing dimension or a change log may need."""),
        run("""
            SELECT removed_reason, order_id, line_no, status, qty, updated_at, _batch_id, _row_no
            FROM silver.order_lines_removed
            ORDER BY removed_reason, order_id, line_no, _batch_id, _row_no
        """),
    ])
    return (silver_ready,)


@app.cell
def _(mo, plt, scalar, silver_ready):
    assert silver_ready
    _bronze = scalar("SELECT COUNT(*) FROM bronze.order_lines")
    _silver = scalar("SELECT COUNT(*) FROM silver.order_lines")
    _copies = scalar("SELECT COUNT(*) FROM silver.order_lines_removed WHERE removed_reason = 'exact copy'")
    _older = scalar("SELECT COUNT(*) FROM silver.order_lines_removed WHERE removed_reason = 'older version'")
    _ok = _bronze == _silver + _copies + _older
    _rev_b = scalar("SELECT SUM(qty * unit_price) FROM bronze.order_lines")
    _rev_s = scalar("SELECT SUM(qty * unit_price) FROM silver.order_lines")

    _fig, _ax = plt.subplots(figsize=(7, 3.2))
    _labels = ["Bronze", "− exact copies", "− older versions", "Silver"]
    _bottoms = [0, _bronze - _copies, _silver, 0]
    _heights = [_bronze, _copies, _older, _silver]
    _colors = ["#8c6d46", "#c0504d", "#e3964a", "#7f8c99"]
    _ax.bar(_labels, _heights, bottom=_bottoms, color=_colors)
    for _i, (_b, _h) in enumerate(zip(_bottoms, _heights)):
        _ax.text(_i, _b + _h / 2, str(_h), ha="center", va="center", color="white", fontweight="bold")
    _ax.set_ylabel("rows")
    _ax.set_title("Reconciliation: Bronze → Silver")
    _ax.spines[["top", "right"]].set_visible(False)
    _fig.tight_layout()

    mo.vstack([
        mo.md("### 6.1 Reconcile: Bronze = Silver + exact copies + older versions"),
        _fig,
        mo.callout(mo.md(
            f"{_bronze} = {_silver} + {_copies} + {_older} → **{'reconciled ✅' if _ok else 'NOT reconciled ❌'}**"),
            kind="success" if _ok else "danger"),
        mo.md(f"""### 6.2 What the business would have seen

    | Revenue from | Amount |
    |---|---|
    | Bronze (no dedup) | {_rev_b} |
    | Silver | {_rev_s} |
    | **Overstated by** | **{_rev_b - _rev_s}** ({(_rev_b - _rev_s) / _rev_s:.0%}) |

    This is the Monday-morning dashboard from the introduction."""),
    ])
    return


@app.cell
def _(con, mo, run, scalar, silver_ready):
    assert silver_ready
    # Section 7 works on its own copy of Silver, so re-running this cell is safe
    con.execute("""
        CREATE OR REPLACE TABLE silver.order_lines_incr AS SELECT * FROM silver.order_lines;

        CREATE OR REPLACE TABLE bronze.batch_4 AS
        SELECT * FROM (VALUES
            (5004, 2, 'BK-777', 1, 31.00, 'shipped', TIMESTAMP '2026-11-19 09:00:00', 4, 'orders_2026-11-19.csv', 1, TIMESTAMP '2026-11-19 23:00:00'),
            (5004, 2, 'BK-777', 1, 31.00, 'shipped', TIMESTAMP '2026-11-19 09:00:00', 4, 'orders_2026-11-19.csv', 2, TIMESTAMP '2026-11-19 23:00:00'),
            (5005, 1, 'BK-101', 2, 24.99, 'placed',  TIMESTAMP '2026-11-19 16:20:00', 4, 'orders_2026-11-19.csv', 3, TIMESTAMP '2026-11-19 23:00:00')
        ) AS t(order_id, line_no, sku, qty, unit_price, status, updated_at, _batch_id, _source_file, _row_no, _ingested_at)
    """).fetchall()

    _raw_merge = run("""
        MERGE INTO silver.order_lines_incr AS t
        USING bronze.batch_4 AS s
        ON t.order_id = s.order_id AND t.line_no = s.line_no
        WHEN MATCHED THEN UPDATE
        WHEN NOT MATCHED THEN INSERT
    """)

    _safe_merge = """
        MERGE INTO silver.order_lines_incr AS t
        USING (SELECT * FROM bronze.batch_4
               QUALIFY ROW_NUMBER() OVER (PARTITION BY order_id, line_no
                                          ORDER BY updated_at DESC, _batch_id, _row_no) = 1) AS s
        ON t.order_id = s.order_id AND t.line_no = s.line_no
        WHEN MATCHED AND s.updated_at > t.updated_at THEN UPDATE
        WHEN NOT MATCHED THEN INSERT
    """
    _before = scalar("SELECT COUNT(*) FROM silver.order_lines_incr")
    con.execute(_safe_merge).fetchall()
    _after_1 = scalar("SELECT COUNT(*) FROM silver.order_lines_incr")
    _snapshot_1 = con.execute("SELECT * FROM silver.order_lines_incr ORDER BY ALL").fetchall()
    con.execute(_safe_merge).fetchall()  # the same batch again (a re-send)
    _after_2 = scalar("SELECT COUNT(*) FROM silver.order_lines_incr")
    _same = _snapshot_1 == con.execute("SELECT * FROM silver.order_lines_incr ORDER BY ALL").fetchall()
    _keys = scalar("SELECT COUNT(DISTINCT (order_id, line_no)) FROM silver.order_lines_incr")

    mo.vstack([
        mo.md("""## 7. Incremental loads: dedup the batch before `MERGE`

    Batch 4 brings order 5004 line 2 `shipped` (printed **twice** by the export) and a new order 5005.
    `MERGE` the raw batch:"""),
        _raw_merge,
        mo.md(f"""Two source rows want to update the same Silver row, so DuckDB refuses.
    Dedup the batch first, and update only when the incoming version is **newer**
    (a late, older file can then never overwrite fresher data):

    ```sql
    {_safe_merge.strip()}
    ```

    | Step | Silver rows |
    |---|---|
    | before batch 4 | {_before} |
    | after the `MERGE` | {_after_1} |
    | after running the same `MERGE` again | {_after_2} (unchanged: **{_same}**) |

    {_after_2} rows, {_keys} distinct keys: still one row per order line. The load is
    **idempotent**: a re-sent file is harmless."""),
        run("""SELECT order_id, line_no, status, updated_at, _batch_id
               FROM silver.order_lines_incr WHERE order_id >= 5004 ORDER BY order_id, line_no"""),
    ])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.vstack([
        mo.md("## 8. ✅ Check yourself"),
        mo.accordion({
            "1. A Bronze table has 1,000 rows and `SELECT DISTINCT *` also returns 1,000. Does it have no duplicates?":
                mo.md("Not necessarily. Lineage columns (`_batch_id`, `_row_no`, `_ingested_at`) make every row unique. "
                      "Compare `SELECT DISTINCT * EXCLUDE (<lineage>)`."),
            "2. Why is `PARTITION BY order_id` alone a bad key for order lines?":
                mo.md("It merges different lines of the same order (5001 has 2 lines): Silver loses real rows and revenue. "
                      "Try it in section 4.1."),
            "3. Why is `PARTITION BY order_id, line_no, status` a bad key?":
                mo.md("`status` changes over time, so the old `placed` version and the new `shipped` version land in "
                      "different windows and both survive. A key must be **stable**."),
            "4. `ROW_NUMBER() OVER (PARTITION BY k ORDER BY updated_at DESC) = 1`: what is missing?":
                mo.md("A unique tie-break (`, _batch_id, _row_no`). With ties on `updated_at`, which row survives "
                      "is not defined and can change between runs."),
            "5. Two customers named Chloe Martin, both with a NULL birth date. Merge them?":
                mo.md("No. `PARTITION BY` treats NULL = NULL, so a plain dedup would merge them. Flag them "
                      "(`needs_review`) and let a human (or another column, e.g. a verified e-mail) decide."),
            "6. Why dedup a batch before `MERGE`, and why `WHEN MATCHED AND s.updated_at > t.updated_at`?":
                mo.md("DuckDB's `MERGE` errors when two source rows hit one target row; the condition stops an older, "
                      "late-arriving version from overwriting newer data, and makes re-runs change nothing."),
        }),
    ])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 9. Cheat sheet

    | Goal | Pattern |
    |---|---|
    | Profile | `COUNT(*)` vs distinct contents vs `COUNT(DISTINCT (k1, k2))` |
    | Show exact copies | `SELECT * EXCLUDE (<lineage>), COUNT(*) … GROUP BY ALL HAVING COUNT(*) > 1` |
    | Remove exact copies, keep lineage | `QUALIFY ROW_NUMBER() OVER (PARTITION BY <all business cols> ORDER BY _batch_id, _row_no) = 1` |
    | One row per composite key | `QUALIFY ROW_NUMBER() OVER (PARTITION BY k1, k2 ORDER BY updated_at DESC, <unique tie-break>) = 1` |
    | Without `QUALIFY` | CTE with `ROW_NUMBER() … AS rn`, then `SELECT * EXCLUDE (rn) … WHERE rn = 1` |
    | DuckDB shortcuts | `DISTINCT ON (k1, k2) … ORDER BY k1, k2, …` · `arg_max(col, updated_at)` |
    | Row hash | `md5(row(c1, c2, …)::VARCHAR)`, never `concat_ws` (skips NULLs) |
    | Keys from text | standardize first: `lower(trim(x))`; NULL key part → flag, don't merge |
    | Audit | removed rows + `removed_reason`; check Bronze = Silver + removed |
    | Incremental | dedup the batch, then `MERGE … WHEN MATCHED AND s.updated_at > t.updated_at` |

    **Rules of thumb:** decide the key with the business · compare business columns, never lineage ·
    end every dedup `ORDER BY` with a unique tie-break · count what you remove and reconcile ·
    dedup every batch before it touches Silver.
    """)
    return


if __name__ == "__main__":
    app.run()
