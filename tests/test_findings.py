"""The written findings quote numbers. These tests recompute them from the query
results, so the report cannot drift away from the data it describes."""

from pathlib import Path

import pytest

FINDINGS = Path(__file__).resolve().parents[1] / "reports" / "findings.md"


@pytest.fixture(scope="module")
def text():
    return FINDINGS.read_text(encoding="utf-8")


def stable(real, measure):
    return {r["grouping"]: r for r in real["stable_period_check"] if r["measure"] == measure}


def test_headline_figures(real, text):
    kpi = real["kpi_summary"][0]
    assert f"{kpi['incidents']:,} IT incidents" in text
    assert f"resolved in {kpi['median_resolve_hours']} hours" in text
    assert f"Overall {kpi['sla_met_pct']}% of incidents met SLA" in text
    assert f"{kpi['problem_linked_pct']}% are linked to a problem record" in text


def test_march_step_change(real, text):
    days = {r["opened_day"]: r for r in real["daily_service_level"]}
    for day in ("2016-03-14", "2016-03-15", "2016-03-16", "2016-03-17"):
        row = days[day]
        assert f"| {day} | {row['incidents']} | {row['sla_met_pct']}% |" in text
    low_run = [days[f"2016-03-{d:02d}"]["sla_met_pct"] for d in range(6, 16)]
    assert f"never rose above {max(low_run)}%" in text
    assert f"moved to {days['2016-03-16']['sla_met_pct']}%" in text
    # The run is exactly those ten days: the days either side are far higher.
    assert days["2016-03-05"]["sla_met_pct"] > 40 and days["2016-03-16"]["sla_met_pct"] > 50


def test_early_and_stable_periods(real, text):
    overall = stable(real, "Overall")["All incidents"]
    early_n, stable_n = overall["early_incidents"], overall["stable_incidents"]
    assert (
        f"| Early: opened before 28 March | {early_n:,} | {overall['early_sla_missed_pct']}% |"
        in text
    )
    assert (
        f"| Stable: opened 28 March to 31 May | {stable_n:,} | "
        f"{overall['stable_sla_missed_pct']}% |"
    ) in text
    assert f"onward it was {100 - overall['stable_sla_missed_pct']:.1f}%" in text
    total = real["kpi_summary"][0]["incidents"]
    all_misses = sum(r["incidents"] - r["sla_met"] for r in real["sla_by_priority"])
    early_misses = round(early_n * overall["early_sla_missed_pct"] / 100)
    assert f"is {100 * early_n / total:.1f}% of incidents" in text
    assert f"but {100 * early_misses / all_misses:.1f}% of all missed SLAs" in text


def test_priority_table(real, text):
    for row in real["sla_by_priority"]:
        line = (
            f"| {row['priority']} | {row['incidents']:,} | "
            f"{row['sla_met']:,} ({row['sla_met_pct']}%) | {row['median_resolve_hours']} h |"
        )
        assert line in text
    urgent = [r for r in real["sla_by_priority"] if r["priority"][0] in "12"]
    met, total = sum(r["sla_met"] for r in urgent), sum(r["incidents"] for r in urgent)
    assert f"{met} of {total}" in text
    assert f"{total - met} of {total} missed" in text
    by_priority = stable(real, "Priority")
    assert (
        f"still miss {by_priority['1 - Critical']['stable_sla_missed_pct']}% and "
        f"{by_priority['2 - High']['stable_sla_missed_pct']}% of the time"
    ) in text
    assert f"{by_priority['3 - Moderate']['stable_sla_missed_pct']}% and Low" in text
    assert f"Low {by_priority['4 - Low']['stable_sla_missed_pct']}%" in text


def test_reassignment_table(real, text):
    by_bucket = stable(real, "Times reassigned")
    for row in real["reassignment_cost"]:
        line = (
            f"| {row['reassignments']} | {row['share_pct']}% | "
            f"{row['median_resolve_hours']} h | {row['sla_missed_pct']}% | "
            f"{by_bucket[row['reassignments']]['stable_sla_missed_pct']}% |"
        )
        assert line in text


def test_miss_sources(real, text):
    paths = real["sla_miss_breakdown"]
    total_misses = sum(r["sla_missed"] for r in paths)
    total = sum(r["incidents"] for r in paths)
    straight = next(
        r
        for r in paths
        if r["handling"] == "Not reassigned" and r["waiting"] == "No wait on caller"
    )
    other_misses = 100 * (total_misses - straight["sla_missed"]) / total_misses
    other_volume = 100 * (total - straight["incidents"]) / total
    assert f"produce {other_misses:.1f}% of all misses" in text
    assert f"account for {other_misses:.0f}% of all SLA" in text
    assert f"making up {other_volume:.0f}% of the volume" in text
    waited = next(r for r in real["waiting_on_user"] if r["path"] == "Waited on caller")
    assert f"median of {waited['median_resolve_hours']} hours" in text
    assert f"{waited['sla_missed_pct']}% of them miss SLA" in text
    by_wait = stable(real, "Waited on caller")
    assert (
        f"({by_wait['Yes']['stable_sla_missed_pct']}% against "
        f"{by_wait['No']['stable_sla_missed_pct']}% in the stable period)"
    ) in text


def test_repeat_issue_tables(real, text):
    issues = real["recurring_issues"]
    specific = sorted(
        (r for r in issues if not r["catch_all_symptom"]), key=lambda r: -r["incidents"]
    )
    for row in specific[:4]:
        line = (
            f"| {row['category']}, {row['symptom']} | {row['incidents']:,} | "
            f"{row['problem_linked']} ({row['problem_linked_pct']}%) | "
            f"{row['median_resolve_hours']} h |"
        )
        assert line in text
    by_hours = sorted(issues, key=lambda r: -r["total_resolve_hours"])
    # The claim that the costliest groups all carry the catch-all symptom.
    assert all(r["catch_all_symptom"] for r in by_hours[:4])
    for row in by_hours[:4]:
        line = (
            f"| {row['category']} | {row['incidents']:,} | "
            f"{row['problem_linked']} ({row['problem_linked_pct']}%) | "
            f"{row['median_resolve_hours']} h | {row['total_resolve_hours']:,.0f} |"
        )
        assert line in text
    assert f"surfaces {by_hours[0]['category']}" in text
    assert f"fix for {specific[0]['category']}, {specific[0]['symptom']}" in text


def test_category_table(real, text):
    pareto = real["category_pareto"]
    for row in pareto[:4]:
        line = (
            f"| {row['category']} | {row['incidents']:,} | {row['share_pct']}% | "
            f"{row['sla_missed_pct']}% | {row['median_resolve_hours']} h |"
        )
        assert line in text
    assert f"account for {pareto[3]['cumulative_pct']}% of incidents" in text
    assert f"eleven account for {pareto[10]['cumulative_pct']}%" in text


def test_data_quality_table(real, text):
    checks = {r["check_name"]: r["affected"] for r in real["data_quality"]}
    total = checks["Incidents"]
    for name, label in [
        ("No configuration item", "No configuration item recorded"),
        ("No symptom", "No symptom recorded"),
        ("No assignment group", "No assignment group"),
        ("No resolution time", "No resolution time"),
        ("Opened outside March to May 2016", "Opened outside March to May 2016"),
        ("Re-categorised after logging", "Re-categorised after logging"),
    ]:
        assert f"| {label} | {checks[name]:,} ({100 * checks[name] / total:.1f}%) |" in text
