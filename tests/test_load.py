import pytest

from incident_analysis.load import LoadError, clean_row, parse_timestamp
from tests.conftest import incident


def test_timestamps_are_day_first_and_become_sortable_iso_text():
    assert parse_timestamp("29/2/2016 01:16") == "2016-02-29 01:16:00"
    assert parse_timestamp("5/3/2016 12:00") == "2016-03-05 12:00:00"
    assert parse_timestamp("?") is None


RAW = {
    "number": "INC0000045", "incident_state": "New", "active": "true",
    "reassignment_count": "2", "reopen_count": "0", "sys_mod_count": "4", "made_sla": "false",
    "caller_id": "Caller 2403", "opened_at": "29/2/2016 01:16", "sys_updated_at": "29/2/2016 01:23",
    "u_symptom": "Symptom 72", "cmdb_ci": "?", "knowledge": "true",
    "u_priority_confirmation": "false", "vendor": "?", "resolved_at": "?",
    "closed_at": "5/3/2016 12:00", "sys_created_at": "29/2/2016 01:23",
}  # fmt: skip


def test_clean_row_types_and_missing_values():
    row = clean_row(RAW)
    assert row["reassignment_count"] == 2 and row["made_sla"] == 0 and row["knowledge"] == 1
    assert row["cmdb_ci"] is None and row["resolved_at"] is None
    assert row["symptom"] == "Symptom 72" and "u_symptom" not in row
    assert row["priority_confirmation"] == 0
    assert row["opened_at"] == "2016-02-29 01:16:00"


def test_clean_row_drops_known_logging_artefacts():
    assert clean_row({**RAW, "incident_state": "-100"})["incident_state"] is None
    assert clean_row({**RAW, "vendor": "code 8s"})["vendor"] is None
    assert clean_row({**RAW, "vendor": "Vendor 1"})["vendor"] == "Vendor 1"


def test_clean_row_rejects_a_bad_boolean():
    with pytest.raises(LoadError, match="made_sla should be true or false"):
        clean_row({**RAW, "made_sla": "yes"})


def test_incidents_table_has_one_row_per_incident_from_the_final_event(make_db):
    db = make_db(
        incident("INC1", "2016-03-07 09:00", 6, made_sla=0, reassignment_count=2,
                 priority="2 - High", category="Category B",
                 first={"priority": "3 - Moderate", "category": "Category A"}),
        incident("INC2", "2016-03-08 10:00", None),
    )  # fmt: skip
    rows = {r["number"]: dict(r) for r in db.execute("SELECT * FROM incidents")}
    assert set(rows) == {"INC1", "INC2"}
    one = rows["INC1"]
    assert one["resolve_hours"] == 6.0 and one["event_count"] == 2
    assert one["priority"] == "2 - High" and one["priority_rank"] == 2
    assert one["first_priority"] == "3 - Moderate" and one["priority_changed"] == 1
    assert one["category_changed"] == 1 and one["reassignment_count"] == 2
    assert rows["INC2"]["resolve_hours"] is None and rows["INC2"]["priority_changed"] == 0


def test_waiting_states_anywhere_in_the_history_are_detected(make_db):
    events = incident("INC1", "2016-03-07 09:00", 48)
    middle = {**events[0], "incident_state": "Awaiting User Info", "sys_mod_count": 1,
              "sys_updated_at": "2016-03-07 11:00:00"}  # fmt: skip
    db = make_db([events[0], middle, events[1]], incident("INC2", "2016-03-07 09:00", 1))
    waited = dict(db.execute("SELECT number, waited_on_user FROM incidents").fetchall())
    assert waited == {"INC1": 1, "INC2": 0}
