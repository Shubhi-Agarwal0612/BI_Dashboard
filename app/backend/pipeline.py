"""
pipeline.py — The orchestrator.

Ties the whole backend into one call:
  username + table
    -> extract schema (from the analyzed database)
    -> get-or-create report suggestions (cache: stored, or generate via LLM #1 + store)
    -> for each report: generate SQL (LLM #2), run it safely, self-correct on error
    -> return the collected results.

Each result is a dict: {title, query, rows, error, attempts}. The pipeline only
PRODUCES results; displaying them is the job of whatever calls it (API / frontend).
"""

from db import get_user_db
from schema import build_schema
from report_store import get_or_create_reports, save_report_sql
from safe_execution import run_with_correction, run_readonly
from chart_suggestor import suggest_charts


def pipeline(username, table):
    # 1. Extract the schema of the analyzed database.
    conn = get_user_db()
    schema = build_schema(conn)
    conn.close()

    # 2. Get the report suggestions (cached if present, else generated + stored).
    reports = get_or_create_reports(username, table, schema)

    # 3. For each report, produce its result — reusing cached SQL when available.
    #    - Cached SQL present  -> run the stored (already-validated) query directly.
    #                             Data may have changed, so we still run it; if it now
    #                             fails (e.g. schema drift), fall back to regeneration.
    #    - No cached SQL       -> generate + self-correct (current behaviour), then
    #                             remember the working query so it can be cached.
    #    SQL is only generated when a scope is actually run (lazy), and cached so the
    #    next run of this scope is deterministic and skips the LLM entirely.
    results = []
    sql_changed = False
    for report in reports:
        cached_sql = report.get("sql")

        if cached_sql:
            success, out, cols = run_readonly(cached_sql)
            if success:
                result = {"title": report["title"], "query": cached_sql,
                          "rows": out, "columns": cols, "error": None,
                          "attempts": 1, "cached": True}
            else:
                # Cached query no longer runs (e.g. schema changed) -> regenerate.
                result = run_with_correction(report, schema)
                report["sql"] = result["query"]
                sql_changed = True
        else:
            # First time this report is run: generate + self-correct, then remember it.
            result = run_with_correction(report, schema)
            if result["error"] is None:
                report["sql"] = result["query"]   # cache only queries that actually ran
                sql_changed = True

        result["charts"] = suggest_charts(result["rows"])
        results.append(result)

    # 4. Write the newly-generated SQL back to the store once (write-once), so future
    #    runs of this scope reuse it. Skipped if nothing new was generated.
    if sql_changed:
        save_report_sql(username, table, reports)

    # 5. Hand back the produced results (no display here — that's the caller's job).
    return results


# ── Quick manual test: the entire backend, end to end ──
if __name__ == "__main__":
    from db import set_user_details
    set_user_details({"dbname": "pagila", "user": "postgres",
                      "password": "postgres", "host": "localhost", "port": 5432})
    username = "shubhi"
    table = None

    results = pipeline(username, table)

    print(f"Pipeline produced {len(results)} report results for "
          f"user '{username}', table '{table}':\n")

    for r in results:
        tag = "CACHED" if r.get("cached") else f"generated, {r['attempts']} attempt(s)"
        print(f"=== {r['title']} ({tag}) ===")
        if r["error"]:
            print(f"  FAILED: {r['error']}")
        else:
            print(f"  OK — {len(r['rows'])} rows. Sample: {r['rows'][:2]}")

    # Run the pipeline a SECOND time to demonstrate caching: the SQL should now be
    # reused (all reports show CACHED, no LLM generation).
    print("\n--- second run (SQL should now be cached) ---\n")
    for r in pipeline(username, table):
        tag = "CACHED" if r.get("cached") else f"generated, {r['attempts']} attempt(s)"
        print(f"=== {r['title']} ({tag}) ===")
        print()