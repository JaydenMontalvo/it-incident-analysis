"""The written findings quote numbers. These tests recompute them from the query
results, so the report cannot drift away from the data it describes."""

from pathlib import Path

import pytest

FINDINGS = Path(__file__).resolve().parents[1] / "reports" / "findings.md"


@pytest.fixture(scope="module")
def text():
    return FINDINGS.read_text(encoding="utf-8")


def pct(part, whole):
    return f"{100 * part / whole:.1f}%"


def period(real, measure):
    return {r["grouping"]: r for r in real["period_check"] if r["measure"] == measure}


def test_headline_figures(real, text):
    kpi = real["kpi_summary"][0]
    assert f"{kpi['incidents']:,} IT incidents" in text
    assert f"which is\n   {kpi['resolved_within_24h_pct']}% overall" in text
    assert f"{kpi['sla_met_pct']}% of incidents have it set to\nmet" in text
    assert f"{kpi['problem_linked_pct']}% of incidents are linked to a\n   problem record" in text
    assert (
        f"Only {kpi['knowledge_used_pct']}% of\n  incidents used a knowledge-base article" in text
    )


def test_sla_flag_evidence(real, text):
    checks = {r["step"]: r for r in real["sla_flag_check"]}
    assert f"| {checks[1]['matching']:,} of {checks[1]['incidents']:,} |" in text
    assert f"| {checks[2]['matching']:,} of {checks[2]['incidents']:,} |" in text
    assert f"| {checks[3]['matching']:,} of {checks[3]['incidents']:,} |" in text
    assert f"| {checks[8]['matching']} of {checks[8]['incidents']} |" in text
    assert f"Only {checks[4]['matching']} incidents were closed in the 14 days" in text
    assert f"and {checks[5]['matching']:,} were closed\non 24 March" in text
    for step, label in ((6, "Opened before 16 March"), (7, "Opened 16 March or later")):
        row = checks[step]
        line = (
            f"| {label} | {row['incidents']:,} | "
            f"{row['matching']} ({pct(row['matching'], row['incidents'])}) |"
        )
        assert line in text


def test_closures_by_day(real, text):
    days = {r["day"]: r for r in real["daily_service_level"]}
    for day in ("2016-03-09", "2016-03-10", "2016-03-15", "2016-03-23", "2016-03-24"):
        assert f"| {day} | {days[day]['closed']:,} |" in text
    # The gap is real on every day in it, not just the ones quoted.
    gap = [days[f"2016-03-{d}"]["closed"] for d in range(10, 24)]
    assert max(gap) < 30 and days["2016-03-24"]["closed"] > 3000


def test_weekly_improvement(real, text):
    weeks = {r["week_end"]: r for r in real["weekly_resolution"]}
    for week in (
        "2016-03-06",
        "2016-03-13",
        "2016-04-03",
        "2016-04-17",
        "2016-05-01",
        "2016-05-22",
    ):
        row = weeks[week]
        line = (
            f"| {week} | {row['opened']:,} | {row['median_resolve_hours']} h | "
            f"{row['resolved_within_24h_pct']}% |"
        )
        assert line in text
    overall = period(real, "Overall")["All incidents"]
    assert f"{overall['march_within_24h_pct']}% of incidents opened in March" in text
    assert f"against {overall['may_within_24h_pct']}% in May" in text
    assert real["data_quality"] and any(
        r["check_name"] == "Incident number below INC0000100" and r["affected"] > 0
        for r in real["data_quality"]
    )


def test_priority_table(real, text):
    for row in real["sla_by_priority"]:
        line = (
            f"| {row['priority']} | {row['incidents']:,} | {row['resolved_within_4h_pct']}% | "
            f"{row['resolved_within_24h_pct']}% | {row['median_resolve_hours']} h |"
        )
        assert line in text
    by_priority = period(real, "Priority")
    critical, moderate = by_priority["1 - Critical"], by_priority["3 - Moderate"]
    assert (
        f"{critical['march_within_24h_pct']}% against {moderate['march_within_24h_pct']}% in March"
    ) in text
    assert (
        f"{critical['may_within_24h_pct']}% against {moderate['may_within_24h_pct']}% in May"
    ) in text


def test_reassignment_table(real, text):
    by_bucket = period(real, "Times reassigned")
    for row in real["reassignment_cost"]:
        check = by_bucket[row["reassignments"]]
        line = (
            f"| {row['reassignments']} | {row['share_pct']}% | "
            f"{row['median_resolve_hours']} h | {row['resolved_within_24h_pct']}% | "
            f"{check['march_within_24h_pct']}% | {check['may_within_24h_pct']}% |"
        )
        assert line in text


def test_waiting_and_paths(real, text):
    waits = {r["path"]: r for r in real["waiting_on_user"]}
    waited, rest = waits["Waited on caller"], waits["Never waited on caller"]
    assert f"the {waited['share_pct']}% of incidents that were ever put in" in text
    assert f"median of {waited['median_resolve_hours']} hours against" in text
    assert f"against {rest['median_resolve_hours']} hours for the rest" in text
    assert (
        f"{waited['resolved_within_24h_pct']}% of them are resolved\n"
        f"within 24 hours against {rest['resolved_within_24h_pct']}%"
    ) in text

    paths = real["handling_paths"]
    labels = {
        ("Reassigned", "No wait on caller"): "Reassigned, no wait on caller",
        ("Reassigned", "Waited on caller"): "Reassigned and waited on caller",
        ("Not reassigned", "No wait on caller"): "Not reassigned, no wait",
        ("Not reassigned", "Waited on caller"): "Not reassigned, waited on caller",
    }
    for row in paths:
        line = (
            f"| {labels[row['handling'], row['waiting']]} | {row['share_of_incidents_pct']}% | "
            f"{row['resolved_within_24h_pct']}% | {row['share_of_slow_pct']}% |"
        )
        assert line in text
    total = sum(r["incidents"] for r in paths)
    slow = sum(r["slow_incidents"] for r in paths)
    straight = next(r for r in paths if labels[r["handling"], r["waiting"]].endswith("no wait"))
    assert f"are {pct(total - straight['incidents'], total)} of incidents and" in text
    assert f"and {pct(slow - straight['slow_incidents'], slow)} of the slow ones" in text
    assert f"{pct(total - straight['incidents'], total)} of the volume" in text


def test_routing(real, text):
    first = {r["first_group"]: r for r in real["first_assignment"]}
    g70, g20 = first["Group 70"], first["Group 20"]
    assert (
        f"first group assigned on {g70['incidents']:,} incidents and {g70['reassigned_pct']}%"
        in text
    )
    assert f"passed on {g20['reassigned_pct']}% of the {g20['incidents']:,} incidents" in text


def test_category_table(real, text):
    pareto = real["category_pareto"]
    for row in pareto[:4]:
        line = (
            f"| {row['category']} | {row['incidents']:,} | {row['share_pct']}% | "
            f"{row['resolved_within_24h_pct']}% | {row['median_resolve_hours']} h |"
        )
        assert line in text
    assert f"account for {pareto[3]['cumulative_pct']}% of incidents" in text
    assert f"eleven account for {pareto[10]['cumulative_pct']}%" in text
    worst = max(pareto, key=lambda r: r["over_24h"])
    assert worst["category"] == "Category 46"
    assert f"day: {worst['over_24h']:,}." in text


def test_repeat_issue_tables(real, text):
    issues = real["recurring_issues"]
    specific = sorted((r for r in issues if r["specific_symptom"]), key=lambda r: -r["incidents"])
    for row in specific[:4]:
        line = (
            f"| {row['category']}, {row['symptom']} | {row['incidents']:,} | "
            f"{row['problem_linked']} ({row['problem_linked_pct']}%) | "
            f"{row['median_resolve_hours']} h |"
        )
        assert line in text
    by_hours = sorted(issues, key=lambda r: -r["total_resolve_hours"])
    # The claim that the costliest groups have no usable symptom.
    assert not any(r["specific_symptom"] for r in by_hours[:4])
    for row in by_hours[:4]:
        line = (
            f"| {row['category']} | {row['symptom']} | {row['incidents']:,} | "
            f"{row['problem_linked']} ({row['problem_linked_pct']}%) | "
            f"{row['median_resolve_hours']} h | {row['total_resolve_hours']:,.0f} |"
        )
        assert line in text
    assert f"surfaces {by_hours[0]['category']}" in text
    assert f"fix for {specific[0]['category']}, {specific[0]['symptom']}" in text


def test_operations_bullets(real, text):
    total = real["kpi_summary"][0]["incidents"]
    groups = {r["assignment_group"]: r for r in real["group_performance"]}
    g70, g10 = groups["Group 70"], groups["Group 10"]
    share = pct(g70["incidents"], total)
    assert f"Group 70 held {g70['incidents']:,} incidents at closure\n  ({share})" in text
    assert f"median of {g70['median_resolve_hours']} hours" in text
    assert (
        f"median of {g10['median_resolve_hours']} hours across {g10['incidents']} incidents" in text
    )

    channels = {r["contact_type"]: r for r in real["contact_channel"]}
    assert f"Phone is {channels['Phone']['share_pct']}% of contacts" in text
    assert (
        f"Self-service is {channels['Self service']['share_pct']}% "
        f"({channels['Self service']['incidents']} incidents)"
    ) in text

    heat = real["arrival_heatmap"]
    office = sum(r["incidents"] for r in heat if r["weekday"] <= 5 and 8 <= r["hour"] < 18)
    weekend = sum(r["incidents"] for r in heat if r["weekday"] >= 6)
    peak = max(heat, key=lambda r: r["incidents"])
    assert (
        f"{pct(office, total)} of incidents arrive on weekdays between 08:00 and\n  18:00" in text
    )
    assert (peak["weekday"], peak["hour"]) == (1, 9)
    assert f"({peak['incidents']} incidents in that hour" in text
    assert f"Weekends are {pct(weekend, total)}" in text

    backlog = {r["week_end"]: r["open_at_week_end"] for r in real["weekly_backlog"]}
    peak_week = max(backlog, key=backlog.get)
    assert peak_week == "2016-03-20"
    assert f"peaked at {backlog[peak_week]:,} in the week ending 20 March 2016" in text
    assert f"fell to\n  {backlog['2016-04-10']:,} by 10 April" in text
    may = [v for week, v in backlog.items() if "2016-04-17" <= week <= "2016-05-29"]
    assert min(may) >= 1250 and max(may) <= 1410


def test_data_quality_table(real, text):
    checks = {r["check_name"]: r["affected"] for r in real["data_quality"]}
    total = checks["Incidents"]
    for name, label in [
        ("No configuration item", "No configuration item recorded"),
        ("No symptom", "No symptom recorded"),
        ("Symptom is the catch-all code", "Symptom is the catch-all code"),
        ("No assignment group", "No assignment group"),
        ("No resolution time", "No resolution time"),
        ("Opened outside March to May 2016", "Opened outside March to May 2016"),
        ("Re-categorised after logging", "Re-categorised after logging"),
    ]:
        assert f"| {label} | {checks[name]:,} ({pct(checks[name], total)}) |" in text
    dense = total - checks["Opened outside March to May 2016"]
    assert f"{pct(dense, total)} of incidents were\nopened in those 13 weeks" in text
