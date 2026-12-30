"""Run every query in sql/queries and export the results."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path

from .load import ROOT, SQL_DIR

QUERY_DIR = SQL_DIR / "queries"
RESULTS_DIR = ROOT / "reports" / "results"


def query_files() -> list[Path]:
    return sorted(QUERY_DIR.glob("*.sql"))


def result_name(path: Path) -> str:
    """'04_category_pareto.sql' -> 'category_pareto'."""
    return path.stem.split("_", 1)[1]


def run_queries(connection: sqlite3.Connection) -> dict[str, dict]:
    """Return {name: {"columns": [...], "rows": [[...], ...]}} for every query file."""
    results = {}
    for path in query_files():
        cursor = connection.execute(path.read_text(encoding="utf-8"))
        results[result_name(path)] = {
            "columns": [column[0] for column in cursor.description],
            "rows": [list(row) for row in cursor.fetchall()],
        }
    return results


def records(result: dict) -> list[dict]:
    """Rows of one result as dictionaries keyed by column name."""
    return [dict(zip(result["columns"], row, strict=True)) for row in result["rows"]]


def export(results: dict[str, dict], directory: Path = RESULTS_DIR) -> None:
    """Write one CSV per query plus a combined results.json."""
    directory.mkdir(parents=True, exist_ok=True)
    for name, result in results.items():
        with open(directory / f"{name}.csv", "w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(result["columns"])
            writer.writerows(result["rows"])
    (directory / "results.json").write_text(
        json.dumps(results, indent=1) + "\n", encoding="utf-8", newline="\n"
    )
