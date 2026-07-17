"""
execute.py — Safe execution + self-correction (the validation layer).

Runs a generated query inside a READ ONLY transaction, so PostgreSQL itself
enforces the read-only policy (any write/DDL is rejected) and reports any
correctness or runtime error (bad column, type error, division by zero, etc.).

If the query fails, the error is fed back to the LLM to regenerate a corrected
query, up to a fixed number of retries.
"""

from db import get_user_db
from llm.sql_generator import generate_sql


MAX_RETRIES = 2   # total attempts = 1 initial + 2 retries = 3


def run_readonly(query):
    """Execute `query` inside a READ ONLY transaction.

    Returns (success, result, columns):
      - on success: (True, list_of_rows, list_of_column_names)
      - on failure: (False, error_message_string, [])
    PostgreSQL rejects any write/DDL here, and reports any correctness/runtime
    error, so a single except block captures both policy and correctness failures.

    Column names come from cursor.description — the names PostgreSQL assigns to the
    result columns (a column name, or the alias the query gave it). Without them the
    frontend can only show bare numbers, leaving the user to guess what each column is.
    """
    conn = get_user_db()
    try:
        cur = conn.cursor()
        cur.execute("BEGIN TRANSACTION READ ONLY")
        cur.execute(query)
        rows = cur.fetchall()
        # description is None for statements that return no result set.
        columns = [d[0] for d in cur.description] if cur.description else []
        cur.execute("COMMIT")
        cur.close()
        return True, rows, columns
    except Exception as e:
        conn.rollback()                 # undo the failed transaction
        return False, str(e), []        # hand the error text back to the caller
    finally:
        conn.close()


def run_with_correction(report, schema):
    """Generate SQL for a report and run it safely, retrying with self-correction
    if PostgreSQL reports an error.

    Returns a dict describing the outcome: the report, the final query, and either
    the result rows or the final error.
    """
    query = generate_sql(report, schema)

    for attempt in range(MAX_RETRIES + 1):       # 1 initial + MAX_RETRIES retries
        success, result, columns = run_readonly(query)

        if success:
            return {
                "title": report["title"],
                "query": query,
                "rows": result,
                "columns": columns,
                "error": None,
                "attempts": attempt + 1,
            }

        # Failed: if we have retries left, ask the LLM to fix it using the error.
        if attempt < MAX_RETRIES:
            query = regenerate_with_error(report, schema, query, result)

    # Exhausted all attempts — return the last error rather than crashing.
    return {
        "title": report["title"],
        "query": query,
        "rows": None,
        "columns": [],
        "error": result,
        "attempts": MAX_RETRIES + 1,
    }


def regenerate_with_error(report, schema, failed_query, error):
    """Ask the LLM to fix a query that failed, given the report, the schema, the
    failed SQL, and the PostgreSQL error message."""
    correction_request = {
        "title": report["title"],
        "description": (
            f"{report['description']}\n\n"
            f"The previous query failed. Fix it.\n"
            f"Failed query:\n{failed_query}\n\n"
            f"PostgreSQL error:\n{error}\n\n"
            f"Return only the corrected PostgreSQL SELECT query."
        ),
    }
    # generate_sql already injects the schema and the SELECT-only rules.
    return generate_sql(correction_request, schema)

if __name__ == "__main__":
    from schema import build_schema
    from db import set_user_details
    set_user_details({"dbname": "pagila", "user": "postgres",
                      "password": "postgres", "host": "localhost", "port": 5432})

    conn = get_user_db()
    schema = build_schema(conn)
    conn.close()

    # A report whose naive query divides by zero, to demo self-correction.
    report = {
        "title": "Average Revenue Per Rental",
        "description": "For each customer, total payments divided by their number of rentals."
    }

    # Start from a KNOWN-BROKEN query (guaranteed division by zero) so the
    # correction loop must do real work.
    broken_query = """
        SELECT c.customer_id,
               SUM(p.amount) / (SELECT COUNT(*) FROM rental r2 WHERE r2.customer_id = c.customer_id AND 1 = 0) AS avg_rev
        FROM customer c
        JOIN payment p ON c.customer_id = p.customer_id
        GROUP BY c.customer_id
    """

    print("=== Demonstrating self-correction on a broken query ===\n")
    query = broken_query
    for attempt in range(MAX_RETRIES + 1):
        success, result, _cols = run_readonly(query)
        print(f"Attempt {attempt + 1}: {'OK' if success else 'FAILED'}")
        if success:
            print(f"  -> Corrected! {len(result)} rows. Sample: {result[:2]}")
            break
        else:
            print(f"  -> Error: {result}")
            if attempt < MAX_RETRIES:
                print("  -> Sending error back to the model to fix...\n")
                query = regenerate_with_error(report, schema, query, result)
                print(f"  -> Model returned a new query:\n{query}\n")
    else:
        print("\nExhausted retries — failed gracefully, no crash.")