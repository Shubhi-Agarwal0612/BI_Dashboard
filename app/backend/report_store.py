"""
cache.py — Consistency / caching layer for report suggestions.

Stores the report suggestions (LLM #1 output) per user + per table in the
application database, so the same user sees a stable set of reports for a table
instead of a freshly-generated (and possibly different) set each time.

- get_or_create_reports: cache-aware retrieval (hit -> stored, miss -> generate + store).
- save_reports: writes a new active report set, deactivating any prior one for that
  user + table (so exactly one row is active at a time).
- regenerate_reports: forces a fresh generation (used by the "regenerate" feature).
"""

import json
from db import get_app_db
from llm.report_suggestor import suggest_reports


def save_reports(username, table, reports):
    """Store a new active report set for (username, table). Any previously active
    set for the same user + table is deactivated first, so only one row is active."""
    final_reports = json.dumps(reports)
    conn = get_app_db()
    cur = conn.cursor()
    if table is None:
        table = 'overview'

    # Deactivate any existing active row for this user + table (soft-delete).
    cur.execute(
        "UPDATE user_reports SET is_active = false "
        "WHERE username = %s AND table_name = %s AND is_active = true",
        (username, table),
    )
    # Insert the new active row (is_active defaults to true, created_at defaults to now).
    cur.execute(
        "INSERT INTO user_reports (username, table_name, reports) VALUES (%s, %s, %s)",
        (username, table, final_reports),
    )

    conn.commit()
    cur.close()
    conn.close()


def get_or_create_reports(username, table, schema):
    """Return the report suggestions for (username, table).

    Cache hit  -> return the stored suggestions (no LLM call).
    Cache miss -> generate via LLM #1, store, and return.
    """
    conn = get_app_db()
    cur = conn.cursor()
    cache_key = "overview" if table is None else table 
    cur.execute(
        "SELECT reports FROM user_reports "
        "WHERE username = %s AND table_name = %s AND is_active = true",
        (username, cache_key),
    )
    reqd_row = cur.fetchone()
    cur.close()
    conn.close()

    if reqd_row is None:
        # Miss: generate and store.
        reports = suggest_reports(schema, table)
        save_reports(username, table, reports)
    else:
        # Hit: psycopg2 returns JSONB already parsed into Python objects.
        reports = reqd_row[0]

    return reports


def regenerate_reports(username, table, schema):
    """Force a fresh set of suggestions for (username, table), replacing the cached
    one. save_reports deactivates the old active row and inserts the new one.

    Note: the new report set has no cached SQL — each report's SQL is regenerated and
    re-cached on the next pipeline run. So regenerating naturally invalidates old SQL."""
    reports = suggest_reports(schema, table)
    save_reports(username, table, reports)
    return reports


def save_report_sql(username, table, reports):
    """Persist the (validated) SQL back onto the active report set for (username, table),
    write-once for the whole list.

    `reports` is the full list of report dicts, each of which may now carry a "sql" key
    (the query that was generated + self-corrected + confirmed to run). We overwrite the
    active row's `reports` JSONB with this enriched list, so the next pipeline run finds
    the cached SQL and skips generation.

    This is the write-back half of SQL caching: the pipeline reads `report["sql"]` if
    present, and calls this once at the end to store any newly-generated queries."""
    conn = get_app_db()
    cur = conn.cursor()
    cache_key = "overview" if table is None else table

    cur.execute(
        "UPDATE user_reports SET reports = %s "
        "WHERE username = %s AND table_name = %s AND is_active = true",
        (json.dumps(reports), username, cache_key),
    )
    conn.commit()
    cur.close()
    conn.close()


# ── Quick manual test: miss then hit ──
if __name__ == "__main__":
    from db import get_user_db, set_user_details
    from schema import build_schema
    set_user_details({"dbname": "pagila", "user": "postgres",
                      "password": "postgres", "host": "localhost", "port": 5432})

    conn = get_user_db()
    schema = build_schema(conn)
    conn.close()

    user = "shubhi"
    table = "customer"

    print("First call (expect a cache MISS -> generates + stores):")
    r1 = get_or_create_reports(user, table, schema)
    print(f"  got {len(r1)} reports")

    print("Second call (expect a cache HIT -> from storage, no LLM):")
    r2 = get_or_create_reports(user, table, schema)
    print(f"  got {len(r2)} reports")

    print("\nSample report:", r1[0])