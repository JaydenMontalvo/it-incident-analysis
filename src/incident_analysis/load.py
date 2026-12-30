"""Load the raw event log from its zip into SQLite and build the incidents table."""

from __future__ import annotations

import csv
import io
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_ZIP = ROOT / "data" / "raw" / "incident_event_log.zip"
DB_PATH = ROOT / "data" / "incidents.db"
SQL_DIR = ROOT / "sql"

MISSING = "?"
TIMESTAMP_COLUMNS = {"opened_at", "sys_created_at", "sys_updated_at", "resolved_at", "closed_at"}
BOOLEAN_COLUMNS = {"active", "made_sla", "knowledge", "priority_confirmation"}
INTEGER_COLUMNS = {"reassignment_count", "reopen_count", "sys_mod_count"}
# Source column name -> name used in the database.
RENAMED = {"u_symptom": "symptom", "u_priority_confirmation": "priority_confirmation"}
# States the source system documents. Anything else is a logging artefact.
KNOWN_STATES = {
    "New", "Active", "Awaiting User Info", "Awaiting Vendor", "Awaiting Problem",
    "Awaiting Evidence", "Resolved", "Closed",
}  # fmt: skip


class LoadError(ValueError):
    pass


def parse_timestamp(text: str) -> str | None:
    """'29/2/2016 01:16' -> '2016-02-29 01:16:00'. The source is day-first."""
    if text == MISSING or not text:
        return None
    return datetime.strptime(text, "%d/%m/%Y %H:%M").strftime("%Y-%m-%d %H:%M:%S")


def clean_row(raw: dict[str, str]) -> dict[str, object]:
    row: dict[str, object] = {}
    for source, text in raw.items():
        column = RENAMED.get(source, source)
        text = text.strip()
        if column in TIMESTAMP_COLUMNS:
            row[column] = parse_timestamp(text)
        elif column in BOOLEAN_COLUMNS:
            if text not in ("true", "false"):
                raise LoadError(f"{raw['number']}: {source} should be true or false, got {text!r}")
            row[column] = int(text == "true")
        elif column in INTEGER_COLUMNS:
            row[column] = int(text)
        else:
            row[column] = None if text == MISSING or text == "" else text
    # Five events carry the state '-100', which is not a real state.
    if row["incident_state"] not in KNOWN_STATES:
        row["incident_state"] = None
    # A few events have a closure code typed into the vendor field.
    if isinstance(row["vendor"], str) and row["vendor"].startswith("code"):
        row["vendor"] = None
    return row


def read_events(zip_path: Path = RAW_ZIP) -> list[dict[str, object]]:
    if not zip_path.is_file():
        raise LoadError(f"{zip_path} not found; see data/DATA_SOURCE.md")
    with zipfile.ZipFile(zip_path) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        if len(names) != 1:
            raise LoadError(f"expected one CSV in {zip_path.name}, found {names}")
        with archive.open(names[0]) as handle:
            reader = csv.DictReader(io.TextIOWrapper(handle, encoding="utf-8", newline=""))
            return [clean_row(raw) for raw in reader]


def run_script(connection: sqlite3.Connection, path: Path) -> None:
    connection.executescript(path.read_text(encoding="utf-8"))


def build_database(
    db_path: Path = DB_PATH, events: list[dict[str, object]] | None = None
) -> sqlite3.Connection:
    """Create the database from scratch and return an open connection to it."""
    events = read_events() if events is None else events
    if not events:
        raise LoadError("no events to load")
    if str(db_path) != ":memory:":
        db_path.parent.mkdir(parents=True, exist_ok=True)
        db_path.unlink(missing_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    run_script(connection, SQL_DIR / "01_schema.sql")
    columns = list(events[0])
    placeholders = ", ".join(f":{c}" for c in columns)
    connection.executemany(
        f"INSERT INTO incident_events ({', '.join(columns)}) VALUES ({placeholders})", events
    )
    run_script(connection, SQL_DIR / "02_incidents.sql")
    connection.commit()
    return connection
