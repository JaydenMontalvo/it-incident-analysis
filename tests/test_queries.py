import pytest

from tests.conftest import incident


def test_kpi_summary_on_hand_computed_data(results_for):
    # Resolution times 1, 2, 3 and 10 hours: median 2.5, 90th percentile 10, mean 4.
    out = results_for(
        incident("INC1", "2016-03-07 09:00", 1),
        incident("INC2", "2016-03-07 10:00", 2, reassignment_count=1),
        incident("INC3", "2016-03-08 09:00", 3, made_sla=0, reassignment_count=3, reopen_count=1),
        incident("INC4", "2016-03-09 09:00", 10, made_sla=0, knowledge=1, problem_id="PRB1"),
        incident("INC5", "2016-03-09 12:00", None),
    )["kpi_summary"][0]
    assert out["incidents"] == 5
    assert out["first_opened"] == "2016-03-07" and out["last_opened"] == "2016-03-09"
    assert out["median_resolve_hours"] == 2.5
    assert out["p90_resolve_hours"] == 10.0
    assert out["mean_resolve_hours"] == 4.0
    assert out["sla_met_pct"] == 60.0
    assert out["reopened_pct"] == 20.0
    assert out["reassigned_pct"] == 40.0 and out["bounced_pct"] == 20.0
    assert out["first_touch_pct"] == 60.0
    assert out["knowledge_used_pct"] == 20.0 and out["problem_linked_pct"] == 20.0


def test_median_of_an_odd_number_of_values_is_the_middle_one(results_for):
    out = results_for(
        *(incident(f"INC{i}", "2016-03-07 09:00", h) for i, h in enumerate([5, 1, 9]))
    )
    assert out["kpi_summary"][0]["median_resolve_hours"] == 5.0


def test_sla_by_priority(results_for):
    rows = results_for(
        incident("INC1", "2016-03-07 09:00", 4, priority="1 - Critical", made_sla=0),
        incident("INC2", "2016-03-07 09:00", 8, priority="1 - Critical", made_sla=1),
        incident("INC3", "2016-03-07 09:00", 2, priority="3 - Moderate"),
        incident("INC4", "2016-03-07 09:00", 2, priority="3 - Moderate"),
    )["sla_by_priority"]
    assert [r["priority"] for r in rows] == ["1 - Critical", "3 - Moderate"]
    critical = rows[0]
    assert critical["incidents"] == 2 and critical["share_pct"] == 50.0
    assert critical["sla_met"] == 1 and critical["sla_met_pct"] == 50.0
    assert critical["median_resolve_hours"] == 6.0
    assert rows[1]["sla_met_pct"] == 100.0


def test_category_pareto_ranks_and_accumulates(results_for):
    data = [incident(f"A{i}", "2016-03-07 09:00", 1, category="Cat A") for i in range(6)]
    data += [
        incident(f"B{i}", "2016-03-07 09:00", 5, category="Cat B", made_sla=0) for i in range(3)
    ]
    data += [incident("C0", "2016-03-07 09:00", 9, category="Cat C")]
    data += [incident("N0", "2016-03-07 09:00", 9, category=None)]
    rows = results_for(*data)["category_pareto"]
    assert [(r["rank"], r["category"], r["incidents"]) for r in rows] == [
        (1, "Cat A", 6), (2, "Cat B", 3), (3, "Cat C", 1),
    ]  # fmt: skip
    assert [r["cumulative_pct"] for r in rows] == [60.0, 90.0, 100.0]
    assert rows[1]["sla_missed"] == 3 and rows[1]["sla_missed_pct"] == 100.0
    assert rows[1]["median_resolve_hours"] == 5.0


def test_reassignment_buckets(results_for):
    rows = results_for(
        incident("INC1", "2016-03-07 09:00", 1),
        incident("INC2", "2016-03-07 09:00", 3),
        incident("INC3", "2016-03-07 09:00", 20, reassignment_count=1, made_sla=0),
        incident("INC4", "2016-03-07 09:00", 50, reassignment_count=3, made_sla=0),
        incident("INC5", "2016-03-07 09:00", 70, reassignment_count=7, made_sla=0),
    )["reassignment_cost"]
    assert [(r["reassignments"], r["incidents"]) for r in rows] == [
        ("0", 2),
        ("1", 1),
        ("3 or more", 2),
    ]
    assert rows[0]["median_resolve_hours"] == 2.0 and rows[0]["sla_missed_pct"] == 0.0
    assert rows[2]["median_resolve_hours"] == 60.0 and rows[2]["sla_missed"] == 2


def test_weekly_backlog_counts_arrivals_resolutions_and_open_incidents(results_for):
    # Week 1 ends Sunday 2016-03-13, week 2 ends 2016-03-20.
    rows = results_for(
        incident("INC1", "2016-03-07 09:00", 2),  # opened and resolved in week 1
        incident("INC2", "2016-03-11 09:00", 24 * 5),  # opened week 1, resolved week 2
        incident("INC3", "2016-03-13 23:30", 1),  # opened late Sunday, resolved Monday
        incident("INC4", "2016-03-14 00:00", 1),  # exactly midnight Monday: week 2
    )["weekly_backlog"]
    assert [(r["week_end"], r["opened"], r["resolved"], r["open_at_week_end"]) for r in rows] == [
        ("2016-03-13", 3, 1, 2),
        ("2016-03-20", 1, 3, 0),
    ]


def test_weekly_backlog_includes_weeks_with_no_activity(results_for):
    rows = results_for(
        incident("INC1", "2016-03-07 09:00", 1),
        incident("INC2", "2016-03-22 09:00", 1),
    )["weekly_backlog"]
    assert [(r["week_end"], r["opened"]) for r in rows] == [
        ("2016-03-13", 1), ("2016-03-20", 0), ("2016-03-27", 1),
    ]  # fmt: skip


def test_arrival_heatmap_uses_monday_as_day_one(results_for):
    rows = results_for(
        incident("INC1", "2016-03-07 09:15", 1),  # Monday
        incident("INC2", "2016-03-07 09:45", 1),
        incident("INC3", "2016-03-13 22:00", 1),  # Sunday
    )["arrival_heatmap"]
    assert [(r["weekday"], r["hour"], r["incidents"]) for r in rows] == [(1, 9, 2), (7, 22, 1)]


def test_recurring_issues_need_fifty_incidents_and_report_problem_links(results_for):
    data = [
        incident(f"R{i}", "2016-03-07 09:00", 2, problem_id="PRB1" if i < 5 else None)
        for i in range(50)
    ]
    data += [incident(f"S{i}", "2016-03-07 09:00", 2, symptom="Symptom 2") for i in range(49)]
    rows = results_for(*data)["recurring_issues"]
    assert len(rows) == 1
    assert rows[0]["symptom"] == "Symptom 1" and rows[0]["incidents"] == 50
    assert rows[0]["problem_linked"] == 5 and rows[0]["problem_linked_pct"] == 10.0
    assert rows[0]["total_resolve_hours"] == 100.0


def test_data_quality_counts(results_for):
    rows = results_for(
        incident("INC1", "2016-03-07 09:00", 1, assignment_group=None, symptom=None),
        incident("INC2", "2016-03-07 09:00", None, category="Cat B", first={"category": "Cat A"}),
    )["data_quality"]
    checks = {r["check_name"]: r["affected"] for r in rows}
    assert checks["Incidents"] == 2 and checks["Events"] == 4
    assert checks["No resolution time"] == 1
    assert checks["No assignment group"] == 1 and checks["No symptom"] == 1
    assert checks["No configuration item"] == 2
    assert checks["Re-categorised after logging"] == 1
    assert checks["Resolved before opened"] == 0


@pytest.mark.parametrize(
    ("hours", "expected"),
    [([7], 7.0), ([1, 2], 2.0), ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 9.0), (list(range(1, 22)), 19.0)],
)
def test_ninetieth_percentile_is_the_value_at_rank_ceil_of_nine_tenths_n(
    results_for, hours, expected
):
    data = [incident(f"INC{i}", "2016-03-07 09:00", h) for i, h in enumerate(hours)]
    assert results_for(*data)["kpi_summary"][0]["p90_resolve_hours"] == expected


def test_events_with_the_same_timestamp_are_ordered_by_update_counter(make_db):
    first, last = incident("INC1", "2016-03-07 09:00", 2, priority="1 - Critical")
    same_time = first["sys_updated_at"]
    # Three updates in the same minute; only the counter says which came last.
    events = [
        {**last, "sys_updated_at": same_time, "sys_mod_count": 2},
        {**first, "sys_mod_count": 0, "priority": "3 - Moderate"},
        {**first, "sys_mod_count": 1, "priority": "2 - High"},
    ]
    row = dict(make_db(events).execute("SELECT * FROM incidents").fetchone())
    assert row["first_priority"] == "3 - Moderate" and row["priority"] == "1 - Critical"
    assert row["event_count"] == 3


def test_sla_flag_check_finds_the_update_on_which_the_flag_changed(make_db):
    from incident_analysis.analysis import records, run_queries

    def history(number, flips_on):
        first, last = incident(number, "2016-04-04 09:00", 2, made_sla=0)
        resolved = {**first, "incident_state": "Resolved", "sys_mod_count": 1,
                    "sys_updated_at": "2016-04-04 11:00:00",
                    "made_sla": 0 if flips_on == "Resolved" else 1}  # fmt: skip
        return [first, resolved, last]

    db = make_db(history("INC1", "Closed"), history("INC2", "Closed"), history("INC3", "Resolved"))
    check = records(run_queries(db)["sla_flag_check"])[0]
    assert check["check_name"] == "Flag turns to missed on the closing update"
    assert (check["incidents"], check["matching"]) == (3, 2)


def test_handling_paths_count_slow_incidents(results_for):
    rows = results_for(
        incident("INC1", "2016-03-07 09:00", 2),
        incident("INC2", "2016-03-07 09:00", 30),
        incident("INC3", "2016-03-07 09:00", 50, reassignment_count=2),
        incident("INC4", "2016-03-07 09:00", 24, reassignment_count=1),
        incident("INC5", "2016-03-07 09:00", None, reassignment_count=1),
    )["handling_paths"]
    by_path = {r["handling"]: r for r in rows}
    # Exactly 24 hours counts as within a day; the unresolved incident is left out.
    assert by_path["Reassigned"]["incidents"] == 2 and by_path["Reassigned"]["slow_incidents"] == 1
    assert by_path["Not reassigned"]["resolved_within_24h_pct"] == 50.0
    assert sum(r["share_of_slow_pct"] for r in rows) == 100.0


class TestRealData:
    """Invariants that must hold across the query results on the real dataset."""

    def test_every_breakdown_accounts_for_every_incident(self, real):
        total = real["kpi_summary"][0]["incidents"]
        assert total == 24918
        assert sum(r["incidents"] for r in real["sla_by_priority"]) == total
        assert sum(r["incidents"] for r in real["reassignment_cost"]) == total
        assert sum(r["incidents"] for r in real["arrival_heatmap"]) == total
        assert sum(r["incidents"] for r in real["waiting_on_user"]) == total
        assert sum(r["incidents"] for r in real["contact_channel"]) == total
        assert sum(r["opened"] for r in real["weekly_resolution"]) <= total
        assert sum(r["opened"] for r in real["monthly_trend"]) == total
        assert sum(r["opened"] for r in real["weekly_backlog"]) == total

    def test_pareto_ends_at_one_hundred_percent(self, real):
        pareto = real["category_pareto"]
        assert pareto[-1]["cumulative_pct"] == 100.0
        assert [r["incidents"] for r in pareto] == sorted(
            (r["incidents"] for r in pareto), reverse=True
        )

    def test_backlog_is_arrivals_minus_resolutions_and_ends_empty(self, real):
        running = 0
        for week in real["weekly_backlog"]:
            running += week["opened"] - week["resolved"]
            assert week["open_at_week_end"] == running
        assert running == 0

    def test_sla_misses_agree_between_queries(self, real):
        by_bucket = sum(r["sla_missed"] for r in real["reassignment_cost"])
        by_priority = sum(r["incidents"] - r["sla_met"] for r in real["sla_by_priority"])
        assert by_bucket == by_priority == 9115

    def test_slow_incidents_agree_between_queries(self, real):
        by_path = sum(r["slow_incidents"] for r in real["handling_paths"])
        by_category = sum(r["over_24h"] for r in real["category_pareto"])
        # The Pareto leaves out the 7 incidents with no category.
        assert 0 <= by_path - by_category <= 7

    def test_percentiles_are_ordered(self, real):
        kpi = real["kpi_summary"][0]
        assert kpi["median_resolve_hours"] < kpi["mean_resolve_hours"] < kpi["p90_resolve_hours"]
        assert kpi["median_resolve_hours"] == pytest.approx(22.1)
