"""
chart_suggester.py — Rule-based visualization suggestion.

Given a report's result rows, suggests appropriate chart types based on the SHAPE
of the data (how many columns, and the type of each), not the report's meaning.

Deterministic and explainable by design: chart selection is a well-understood
problem (data shape -> chart type), so rules are used rather than an LLM. This is
cheaper, instant, and every suggestion can be explained. The frontend shows these
as options (a dropdown); the user can pick any or override.

Returns a ranked list (best first). 'table' is the universal fallback and appears
in most lists because a data grid always works.
"""

from datetime import date, datetime
from decimal import Decimal


def column_types(sample_row):
    """Classify each column as 'numeric', 'temporal', or 'text' by inspecting a
    sample value from each column."""
    types = []
    for value in sample_row:
        if isinstance(value, bool):
            # bool is a subclass of int in Python — treat as categorical, not numeric.
            types.append("text")
        elif isinstance(value, (int, float, Decimal)):
            types.append("numeric")
        elif isinstance(value, (date, datetime)):
            types.append("temporal")
        else:
            types.append("text")
    return types


def suggest_charts(rows):
    """Suggest up to a few chart types for a result set, best first.
    Falls back to ['table'] when the data is empty or the shape doesn't match a
    known chart pattern."""

    # Empty result: nothing to plot — a table (or "no data" message) is all that fits.
    if not rows:
        return ["table"]

    sample = rows[0]
    types = column_types(sample)
    num_cols = len(types)
    numerics = types.count("numeric")
    temporals = types.count("temporal")
    texts = types.count("text")

    # --- single value (one row, one numeric column) -> a KPI card ---
    if num_cols == 1 and numerics == 1 and len(rows) == 1:
        return ["kpi", "table"]

    # --- one category + one number -> bar (pie if few categories) ---
    if num_cols == 2 and texts == 1 and numerics == 1:
        if len(rows) <= 6:
            return ["bar", "pie", "table"]
        return ["bar", "table"]

    # --- one time column + one number -> line (a trend over time) ---
    if num_cols == 2 and temporals == 1 and numerics == 1:
        return ["line", "bar", "table"]

    # --- two numbers -> scatter (relationship between them) ---
    if num_cols == 2 and numerics == 2:
        return ["scatter", "table"]

    # --- one category + several numbers -> grouped bar ---
    if texts == 1 and numerics >= 2:
        return ["bar", "table"]

    # --- time + several numbers -> multi-line ---
    if temporals == 1 and numerics >= 2:
        return ["line", "table"]

    # --- fallback: nothing matched cleanly -> just show the data ---
    return ["table"]


# ── Quick manual test ──
if __name__ == "__main__":
    from decimal import Decimal
    import datetime as dt

    tests = {
        "single value":        [(Decimal("61312.04"),)],
        "category + number":   [("Action", 480), ("Comedy", 420), ("Drama", 510)],
        "month + number":      [(dt.date(2022, 1, 1), 3033), (dt.date(2022, 2, 1), 10171)],
        "two numbers":         [(120, 45), (90, 30), (150, 60)],
        "empty":               [],
        "many text columns":   [("MARY", "SMITH", "mary@x.org")],
    }
    for name, rows in tests.items():
        print(f"{name:20} -> {suggest_charts(rows)}")