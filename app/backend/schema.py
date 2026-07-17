"""
schema.py — Dynamic schema extraction for the BI dashboard.

Reads the structure of whatever PostgreSQL database is connected and produces a
SQL DDL (CREATE TABLE) text block to feed the LLM as context. Contains no
database-specific names: everything is read from the system catalogs at runtime,
so the same code works on any PostgreSQL database.
"""


# ── 1. Fetch columns + types for every real base table ──
def get_columns(conn):
    """Returns rows of (table_name, column_name, data_type) for real base tables
    only — no views, no partition child tables."""
    cur = conn.cursor()
    cur.execute("""
        SELECT pg_class.relname  AS table_name,
               pg_attribute.attname AS column_name,
               format_type(pg_attribute.atttypid, pg_attribute.atttypmod) AS data_type
        FROM pg_class
        JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace
        JOIN pg_attribute ON pg_attribute.attrelid = pg_class.oid
        WHERE pg_namespace.nspname = 'public'
          AND pg_class.relkind IN ('r', 'p')
          AND NOT pg_class.relispartition
          AND pg_attribute.attnum > 0
          AND NOT pg_attribute.attisdropped
        ORDER BY pg_class.relname, pg_attribute.attnum
    """)
    rows = cur.fetchall()
    cur.close()
    return rows


# ── 2. Fetch constraints (primary keys + foreign keys) ──
def get_constraints(conn):
    """Returns two lists: primary keys and foreign keys, each as
    (table_name, definition). Partition-child duplicates are collapsed back to
    the parent table name and de-duplicated."""
    cur = conn.cursor()

    # Primary keys (contype = 'p')
    cur.execute("""
        SELECT DISTINCT
               regexp_replace(conrelid::regclass::text, '_p\\d{4}_\\d{2}$', '') AS table_name,
               pg_get_constraintdef(pg_constraint.oid) AS definition
        FROM pg_constraint
        JOIN pg_namespace ON pg_namespace.oid = pg_constraint.connamespace
        WHERE pg_constraint.contype = 'p'
          AND pg_namespace.nspname = 'public'
        ORDER BY table_name
    """)
    primary_keys = cur.fetchall()

    # Foreign keys (contype = 'f')
    cur.execute("""
        SELECT DISTINCT
               regexp_replace(conrelid::regclass::text, '_p\\d{4}_\\d{2}$', '') AS table_name,
               pg_get_constraintdef(pg_constraint.oid) AS definition
        FROM pg_constraint
        JOIN pg_namespace ON pg_namespace.oid = pg_constraint.connamespace
        WHERE pg_constraint.contype = 'f'
          AND pg_namespace.nspname = 'public'
        ORDER BY table_name
    """)
    foreign_keys = cur.fetchall()

    cur.close()
    return primary_keys, foreign_keys


# ── 3. Friendly, human-readable labels for tables ──
def prettify(table_name):
    """Turn a raw table name into a human-friendly label as a fallback.
    e.g. 'film_actor' -> 'Film Actor', 'customer' -> 'Customer'."""
    return table_name.replace("_", " ").title()


def get_table_labels(conn):
    """Return {table_name: friendly_label} for every real base table.

    Prefers the database's own table COMMENT (a human-written description stored in
    the catalogs) when one exists, since that's the most accurate label and reading
    it is a fast catalog lookup — no LLM needed. Falls back to a prettified version
    of the table name when no comment is set (most databases don't set comments).
    """
    cur = conn.cursor()
    cur.execute("""
        SELECT pg_class.relname AS table_name,
               obj_description(pg_class.oid) AS comment
        FROM pg_class
        JOIN pg_namespace ON pg_namespace.oid = pg_class.relnamespace
        WHERE pg_namespace.nspname = 'public'
          AND pg_class.relkind IN ('r', 'p')
          AND NOT pg_class.relispartition
        ORDER BY pg_class.relname
    """)
    rows = cur.fetchall()
    cur.close()

    labels = {}
    for table_name, comment in rows:
        # Use the DB's own comment if present and non-empty; otherwise prettify the name.
        labels[table_name] = comment.strip() if comment and comment.strip() else prettify(table_name)
    return labels


# ── 4. Assemble everything into a DDL text block ──
def build_schema(conn):
    """Runs the fetchers and assembles a CREATE TABLE DDL block describing the
    whole database. This string is what gets dropped into the LLM prompt."""
    columns = get_columns(conn)
    primary_keys, foreign_keys = get_constraints(conn)

    # Group columns by table → {table_name: ["col type", "col type", ...]}
    tables = {}
    for table_name, column_name, data_type in columns:
        tables.setdefault(table_name, []).append(f"{column_name} {data_type}")

    # Group constraint definitions by table → {table_name: ["PRIMARY KEY (...)", ...]}
    constraints = {}
    for table_name, definition in primary_keys + foreign_keys:
        constraints.setdefault(table_name, []).append(definition)

    # Build a CREATE TABLE block per table
    blocks = []
    for table_name, cols in tables.items():
        lines = list(cols) + constraints.get(table_name, [])
        body = ",\n  ".join(lines)
        blocks.append(f"CREATE TABLE {table_name} (\n  {body}\n);")

    return "\n\n".join(blocks)


# ── Quick manual test ──
if __name__ == "__main__":
    from db import get_user_db, set_user_details
    set_user_details({"dbname": "pagila", "user": "postgres",
                      "password": "postgres", "host": "localhost", "port": 5432})
    conn = get_user_db()
    print(build_schema(conn))
    print("\n--- friendly table labels ---")
    for name, label in get_table_labels(conn).items():
        print(f"  {name:20} -> {label}")
    conn.close()