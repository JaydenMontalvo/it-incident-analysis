"""The written findings quote numbers. These tests recompute them from the query
results, so the report cannot drift away from the data it describes."""

from pathlib import Path

import pytest

FINDINGS = Path(__file__).resolve().parents[1] / "reports" / "findings.md"


@pytest.fixture(scope="module")
def text():
    return FINDINGS.read_text(encoding="utf-8")


def test_headline_figures(real, text):
    kpi = real["kpi_summary"][0]
    assert f"{kpi['incidents']:,} IT incidents" in text
    assert f"resolved in {kpi['median_resolve_hours']} hours" in text
    assert f"Overall {kpi['sla_met_pct']}% of incidents met SLA" in text
    assert f"{kpi['problem_linked_pct']}% are linked to a problem record" in text


def test_priority_table(real, text):
    for row in real["sla_by_priority"]:
        line = (
            f"| {row['priority']} | {row['incidents']:,} | "
            f"{row['sla_met']:,} ({row['sla_met_pct']}%) | {row['median_resolve_hours']} h |"
        )
        assert line in text
    urgent = [r for r in real["sla_by_priority"] if r["priority"][0] in "12"]
    met, total = sum(r["sla_met"] for r in urgent), sum(r["incidents"] for r in urgent)
    assert f"{met} of {total} Critical and High" in text
    assert f"{total - met} of {total} missed" in text


def test_reassignment_table(real, text):
    for row in real["reassignment_cost"]:
        line = (
            f"| {row['reassignments']} | {row['share_pct']}% | "
            f"{row['median_resolve_hours']} h | {row['sla_missed_pct']}% |"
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


def test_top_recurring_issue_by_hours(real, text):
    ranked = sorted(real["recurring_issues"], key=lambda r: -r["total_resolve_hours"])
    for row in ranked[:5]:
        line = (
            f"| {row['category']}, {row['symptom']} | {row['incidents']:,} | "
            f"{row['problem_linked']} ({row['problem_linked_pct']}%) | "
            f"{row['median_resolve_hours']} h | {row['total_resolve_hours']:,.0f} |"
        )
        assert line in text
    assert f"starting with {ranked[0]['category']}" in text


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
