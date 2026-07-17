"""
evaluate.py — Evaluation runner for the SQL generator (LLM #2).

For each labelled test case:
  - Generated side: run_with_correction(report, schema) -> generated result rows
    (this includes self-correction, so it measures what the user actually experiences).
  - Gold side:      run_readonly(gold_sql) -> the known-correct result rows.
  - Compare the two result sets, order-independent, by stringifying each row.

Reports accuracy per difficulty tier. Cases with gold_sql = None (unanswerable /
ambiguous) can't be scored by result-matching, so they're collected for manual review.
"""

from db import get_user_db
from schema import build_schema
from safe_execution import run_with_correction, run_readonly
from test_set import TEST_SET


def row_values(row):
    """A row as a sorted tuple of stringified values, so column ORDER within the row
    doesn't matter and types compare loosely (Decimal('4.99') == 4.99)."""
    return tuple(sorted(str(value) for value in row))


def gold_is_covered(generated_rows, gold_rows, allow_shape_difference=False):
    """SUBSET MATCH: the generated result is correct if it contains all of the gold
    data. For every gold row, there must be a generated row that contains all of the
    gold row's values (extra columns in the generated row are allowed; column order
    is ignored). Missing or wrong gold data -> fails.

    Definition of correct: 'returns all the gold data, regardless of column order or
    extra columns.' Extra columns allowed; missing/wrong values not allowed.

    allow_shape_difference: for hand-verified cases where the model returns the
    correct VALUES in a different shape (e.g. pivoting active/inactive counts into
    columns instead of rows), we check that all gold values appear in the generated
    result and skip the row-count requirement. Used only on flagged cases.
    """
    if allow_shape_difference:
        # Flatten every value the generated result contains, and check each gold
        # value is present somewhere. (Row count / shape ignored.)
        gen_all_values = set()
        for row in generated_rows:
            gen_all_values.update(str(v) for v in row)
        gold_all_values = set()
        for row in gold_rows:
            gold_all_values.update(str(v) for v in row)
        return gold_all_values.issubset(gen_all_values)

    gen_valuesets = [set(str(v) for v in row) for row in generated_rows]

    for gold_row in gold_rows:
        gold_vals = set(str(v) for v in gold_row)
        # Is there a generated row whose values include all of this gold row's values?
        if not any(gold_vals.issubset(gen_set) for gen_set in gen_valuesets):
            return False
    # Require row COUNTS match too, so a generated result can't "cover" gold by
    # collapsing or duplicating rows (e.g. gold has 16 rows, generated has 2).
    return len(generated_rows) == len(gold_rows)


def evaluate(limit_per_tier=None, only_tier=None, only_titles=None):
    """Run the eval. Debug options to save tokens:
      limit_per_tier=2   -> at most 2 cases per tier
      only_tier="hard"   -> just one tier
      only_titles=[...]  -> ONLY these report titles (e.g. re-run known failures)."""
    # Populate the connection store (standalone runs have no /connect call).
    from db import set_user_details
    set_user_details({"dbname": "pagila", "user": "postgres",
                      "password": "postgres", "host": "localhost", "port": 5432})

    # Schema is needed to generate SQL.
    conn = get_user_db()
    schema = build_schema(conn)
    conn.close()

    # Per-tier tally: {tier: {"correct": int, "total": int}}
    tally = {}
    failures = []          # scored cases that came out wrong (for inspection)
    manual_review = []     # gold_sql is None (unanswerable / ambiguous)

    # Optionally shrink the run to save tokens (debug), keeping tier balance.
    cases = TEST_SET
    if only_titles is not None:
        wanted = set(only_titles)
        cases = [c for c in cases if c['report']['title'] in wanted]
    if only_tier is not None:
        cases = [c for c in cases if c['difficulty'] == only_tier]
    if limit_per_tier is not None:
        seen = {}
        limited = []
        for c in cases:
            t = c['difficulty']
            seen[t] = seen.get(t, 0)
            if seen[t] < limit_per_tier:
                limited.append(c)
                seen[t] += 1
        cases = limited
    print(f'Running {len(cases)} of {len(TEST_SET)} cases '
          f'(limit_per_tier={limit_per_tier}, only_tier={only_tier})\n')

    for case in cases:
        tier = case["difficulty"]
        report = case["report"]
        gold_sql = case["gold_sql"]

        # --- Behaviour-based cases (no single gold answer) ---
        if gold_sql is None:
            outcome = run_with_correction(report, schema)
            manual_review.append({
                "title": report["title"],
                "generated_query": outcome["query"],
                "generated_rows": outcome["rows"],
                "error": outcome["error"],
                "note": case.get("eval_note", ""),
            })
            continue

        # --- Scored cases ---
        tally.setdefault(tier, {"correct": 0, "total": 0})
        tally[tier]["total"] += 1

        # Generated side (with self-correction).
        outcome = run_with_correction(report, schema)

        # If generation failed entirely (error, no rows), it's simply incorrect.
        if outcome["error"] is not None or outcome["rows"] is None:
            failures.append({
                "title": report["title"], "tier": tier,
                "generated_query": outcome["query"],
                "reason": f"generation failed: {outcome['error']}",
            })
            continue

        # Gold side (just run the known-correct query).
        gold_ok, gold_result, _gold_cols = run_readonly(gold_sql)
        if not gold_ok:
            # The gold query itself errored — that's a problem with the test set,
            # not the system. Flag it so it can be fixed.
            failures.append({
                "title": report["title"], "tier": tier,
                "reason": f"GOLD QUERY ERROR (fix the test set): {gold_result}",
            })
            continue

        # Compare: is all the gold data present in the generated result?
        allow_shape = case.get("allow_shape_difference", False)
        if gold_is_covered(outcome["rows"], gold_result, allow_shape):
            tally[tier]["correct"] += 1
        else:
            failures.append({
                "title": report["title"], "tier": tier,
                "generated_query": outcome["query"],
                "gold_sql": gold_sql,
                "generated_rows": outcome["rows"][:3],
                "gold_rows": gold_result[:3],
                "reason": "result sets differ",
            })

    # ---------- Report ----------
    print("=" * 60)
    print("ACCURACY BY DIFFICULTY TIER")
    print("=" * 60)
    overall_correct = overall_total = 0
    for tier in ["easy", "medium", "hard", "edge"]:
        if tier in tally:
            c, t = tally[tier]["correct"], tally[tier]["total"]
            overall_correct += c
            overall_total += t
            pct = (c / t * 100) if t else 0
            print(f"  {tier:<8}: {c}/{t}  ({pct:.0f}%)")
    if overall_total:
        print(f"  {'overall':<8}: {overall_correct}/{overall_total}  "
              f"({overall_correct / overall_total * 100:.0f}%)")

    print("\n" + "=" * 60)
    print(f"FAILURES ({len(failures)}) — for inspection")
    print("=" * 60)
    for f in failures:
        print(f"\n[{f['tier']}] {f['title']}")
        print(f"  reason: {f['reason']}")
        if "generated_rows" in f:
            print(f"  generated sample: {f['generated_rows']}")
            print(f"  gold sample:      {f['gold_rows']}")
            print(f"  generated sql: {f['generated_query']}")
            print(f"  gold sql: {f['gold_sql']}")

    print("\n" + "=" * 60)
    print(f"MANUAL REVIEW ({len(manual_review)}) — behaviour-based edge cases")
    print("=" * 60)
    for m in manual_review:
        print(f"\n{m['title']}")
        print(f"  note: {m['note']}")
        if m["error"]:
            print(f"  system response: {m['error']}")
        else:
            print(f"  generated query: {m['generated_query']}")
            print(f"  rows returned: {len(m['generated_rows']) if m['generated_rows'] else 0}")


if __name__ == "__main__":
    import sys
    # Usage:
    #   python3 evaluation.py            -> cheap debug run (2 per tier)
    #   python3 evaluation.py full       -> full run (all 31 cases)
    KNOWN_FAILURES = [
        "Active vs Inactive Customers",
        "Average Payment by Store",
        "Films Never Rented",
        "Top-Paying Customer Per Store",
        "Top 3 Films Per Category",
        "Customers Above Their Store's Average",
        "Active vs Inactive Customer Count",
        "Number of Returned Rentals",
    ]
    mode = sys.argv[1] if len(sys.argv) > 1 else "failures"
    if mode == "full":
        evaluate()                              # all 31 cases
    elif mode == "failures":
        evaluate(only_titles=KNOWN_FAILURES)    # cheap: only known-failing cases
    else:
        evaluate(limit_per_tier=2)              # small balanced sample