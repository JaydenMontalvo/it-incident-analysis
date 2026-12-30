from pathlib import Path

import pytest

from incident_analysis.analysis import records, run_queries
from incident_analysis.load import RAW_ZIP, build_database

BASE = {
    "number": "INC1", "incident_state": "New", "active": 1, "reassignment_count": 0,
    "reopen_count": 0, "sys_mod_count": 0, "made_sla": 1, "caller_id": "Caller 1",
    "opened_by": "Opened by 1", "opened_at": "2016-03-07 09:00:00",
    "sys_created_by": "Created by 1", "sys_created_at": "2016-03-07 09:00:00",
    "sys_updated_by": "Updated by 1", "sys_updated_at": "2016-03-07 09:00:00",
    "contact_type": "Phone", "location": "Location 1", "category": "Category A",
    "subcategory": "Subcategory 1", "symptom": "Symptom 1", "cmdb_ci": None,
    "impact": "2 - Medium", "urgency": "2 - Medium", "priority": "3 - Moderate",
    "assignment_group": "Group 1", "assigned_to": "Resolver 1", "knowledge": 0,
    "priority_confirmation": 0, "notify": "Do Not Notify", "problem_id": None, "rfc": None,
    "vendor": None, "caused_by": None, "closed_code": "code 1", "resolved_by": "Resolved by 1",
    "resolved_at": None, "closed_at": "2016-03-20 12:00:00",
}  # fmt: skip


def incident(number, opened, hours, **final):
    """Two events for one incident: logged, then closed `hours` after opening.

    Keyword arguments set fields on the final event. `first` sets fields on the
    first event only, to model something that changed after logging.
    """
    from datetime import datetime, timedelta

    first_overrides = final.pop("first", {})
    opened_at = datetime.strptime(opened, "%Y-%m-%d %H:%M")
    resolved = None if hours is None else opened_at + timedelta(hours=hours)
    stamp = "%Y-%m-%d %H:%M:%S"
    shared = {
        "number": number,
        "opened_at": opened_at.strftime(stamp),
        "resolved_at": resolved.strftime(stamp) if resolved else None,
    }
    start = {**BASE, **shared, "sys_updated_at": opened_at.strftime(stamp), **first_overrides}
    end = {
        **BASE, **shared, "incident_state": "Closed", "active": 0, "sys_mod_count": 3,
        "sys_updated_at": (resolved or opened_at + timedelta(days=5)).strftime(stamp), **final,
    }  # fmt: skip
    return [start, end]


@pytest.fixture
def make_db():
    def make(*incidents):
        events = [event for pair in incidents for event in pair]
        return build_database(Path(":memory:"), events)

    return make


@pytest.fixture
def results_for(make_db):
    def run(*incidents):
        return {name: records(r) for name, r in run_queries(make_db(*incidents)).items()}

    return run


@pytest.fixture(scope="session")
def real():
    """Query results on the real dataset. Skipped if the zip is not present."""
    if not RAW_ZIP.is_file():
        pytest.skip("raw dataset not present")
    connection = build_database(Path(":memory:"))
    return {name: records(r) for name, r in run_queries(connection).items()}
