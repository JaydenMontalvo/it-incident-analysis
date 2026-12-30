"""The `incidents` command: rebuild the database, results and reports from the raw zip."""

from __future__ import annotations

import argparse
import sys

from .analysis import RESULTS_DIR, export, run_queries
from .dashboard import build_dashboard
from .load import DB_PATH, ROOT, LoadError, build_database
from .workbook import build_workbook

REPORTS_DIR = ROOT / "reports"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="incidents",
        description="Rebuild the incident database, query results, dashboard and workbook.",
    )
    parser.add_argument("command", choices=["build"], help="build everything from the raw zip")
    parser.parse_args(argv)

    try:
        connection = build_database()
    except LoadError as exc:
        print(f"incidents: {exc}", file=sys.stderr)
        return 2
    incidents = connection.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
    print(f"Loaded {incidents:,} incidents into {DB_PATH.relative_to(ROOT)}")

    results = run_queries(connection)
    export(results)
    print(f"Ran {len(results)} queries; results in {RESULTS_DIR.relative_to(ROOT)}")

    reports = ((build_dashboard, "dashboard.html"), (build_workbook, "incident_kpis.xlsx"))
    for build, name in reports:
        build(results, REPORTS_DIR / name)
        print(f"Wrote {(REPORTS_DIR / name).relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
