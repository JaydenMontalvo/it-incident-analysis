"""The dashboard and the workbook, built from the committed query results."""

import copy
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import openpyxl
import pytest

from incident_analysis import dashboard as dashboard_module
from incident_analysis import workbook as workbook_module
from incident_analysis.analysis import RESULTS_DIR, records
from incident_analysis.dashboard import (
    BUSY_DAY_MIN,
    FIRST_GROUP_TOP,
    LAST_CHARTED_WEEK,
    REPEAT_TOP,
    ReportError,
    build_dashboard,
    render_dashboard,
)
from incident_analysis.workbook import HEADER_ROW, SHEET_ORDER, build_workbook

HEADINGS = [
    "The SLA flag measures closure, not resolution",
    "Resolution got faster over three months",
    "Higher priority means slower",
    "Handovers and waiting on the caller",
    "Top categories (Pareto)",
    "Repeat issues",
    "Workload and backlog",
    "When incidents arrive",
    "Resolver groups",
    "Data quality and limits",
]
REMOVED_RESULTS = ("stable_period_check", "sla_miss_breakdown")


@pytest.fixture(scope="module")
def results():
    path = RESULTS_DIR / "results.json"
    if not path.is_file():
        pytest.skip("reports/results/results.json not present; run `incidents build`")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def kpi(results):
    return records(results["kpi_summary"])[0]


@pytest.fixture(scope="module")
def periods(results):
    return {(r["measure"], r["grouping"]): r for r in records(results["period_check"])}


@pytest.fixture(scope="module")
def page(results, tmp_path_factory):
    path = tmp_path_factory.mktemp("dashboard") / "nested" / "dashboard.html"
    build_dashboard(results, path)
    return path.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def book(results, tmp_path_factory):
    path = tmp_path_factory.mktemp("workbook") / "nested" / "incident_kpis.xlsx"
    build_workbook(results, path)
    return openpyxl.load_workbook(path)


def pct(value):
    return f"{value:.1f}%"


def svgs(page):
    return re.findall(r"<svg\b.*?</svg>", page, flags=re.DOTALL)


def svg(page, chart_id):
    return ET.fromstring(next(c for c in svgs(page) if f'"{chart_id}-title"' in c))


def texts(root, cls):
    """Text of every <text> or <tspan> in the chart that carries this class."""
    return ["".join(e.itertext()) for e in root.iter() if cls in (e.get("class") or "").split()]


def html_table(page, caption):
    """Body rows of the table with this caption, each a list of cell texts."""
    block = re.search(
        rf"<table><caption[^>]*>{re.escape(caption)}</caption>.*?</table>", page, flags=re.DOTALL
    ).group(0)
    body = block.split("<tbody>")[1]
    return [
        [re.sub(r"<[^>]+>", "", cell) for cell in re.findall(r"<td.*?</td>", row, flags=re.DOTALL)]
        for row in re.findall(r"<tr>.*?</tr>", body, flags=re.DOTALL)
    ]


def table(sheet):
    """Data rows of a sheet as dictionaries keyed by the header row."""
    rows = sheet.iter_rows(min_row=HEADER_ROW, values_only=True)
    headers = next(rows)
    return [dict(zip(headers, row, strict=True)) for row in rows]


# ------------------------------------------------------------------- dashboard


def test_dashboard_is_one_self_contained_file(page):
    assert page.startswith("<!doctype html>")
    assert "http://" not in page and "https://" not in page
    assert "<link" not in page and "<script" not in page and "@import" not in page
    assert not re.search(r"\bsrc\s*=", page)
    assert "url(" not in page


def test_dashboard_shows_the_headline_figures(page, kpi):
    assert "<h1>IT incident analysis</h1>" in page
    assert "24,918 incidents opened 29 Feb 2016 to 16 Feb 2017" in page
    assert "CC BY 4.0" in page
    for figure in ("24,918", "22.1 h", "381.6 h", "15.9 days", "51.7%", "45.6%", "1.1%", "54.1%"):
        assert f"<dd>{figure}</dd>" in page or f'<dd class="sub">{figure}</dd>' in page
    # The same figures, derived from the results rather than typed in.
    assert f"<dd>{kpi['incidents']:,}</dd>" in page
    assert f"<dd>{kpi['median_resolve_hours']:.1f} h</dd>" in page
    assert (
        f"<dt>Resolved within 24 hours</dt><dd>{pct(kpi['resolved_within_24h_pct'])}</dd>" in page
    )


def test_sla_flag_is_not_a_headline_or_a_performance_measure(page, kpi):
    headline = page.split('<dl class="figures"')[1].split("</dl>")[0]
    assert "SLA" not in headline and pct(kpi["sla_met_pct"]) not in headline
    assert "stable period" not in page.lower()
    assert "recorded or configured" not in page
    assert "SLA missed" not in page and "missed SLA" not in page
    # After the section that explains the flag, the page does not mention SLA again
    # except in the list of limits.
    after = page.split("<h2>Resolution got faster over three months</h2>")[1]
    body, limits = after.split('<ul class="limits"')
    assert "SLA" not in body
    assert "measures closure, not resolution" in limits


def test_removed_results_are_not_used_anywhere(results):
    assert not set(REMOVED_RESULTS) & set(results)
    for module in (dashboard_module, workbook_module):
        source = Path(module.__file__).read_text(encoding="utf-8")
        for name in (*REMOVED_RESULTS, "catch_all_symptom", "sla_missed"):
            assert name not in source, (module.__name__, name)


def test_dashboard_has_every_section_in_order(page):
    assert re.findall(r"<h2>(.*?)</h2>", page) == HEADINGS
    assert "Generated from the SQL in <code>sql/queries</code>" in page


def test_every_chart_is_well_formed_svg_with_a_title(page):
    charts = svgs(page)
    assert len(charts) == 6  # flag, weekly resolution, priority, Pareto, backlog, arrivals
    for chart in charts:
        root = ET.fromstring(chart)
        assert root.tag == "svg" and root.get("role") == "img"
        title = root.find("title")
        assert title is not None and len(title.text) > 20
        assert root.get("aria-labelledby") == title.get("id")


def test_flag_chart_labels_the_closure_spike_and_gap_from_the_data(page, results):
    days = records(results["daily_service_level"])
    peak = max(days, key=lambda d: d["closed"])
    assert peak["day"] == "2016-03-24"
    root = svg(page, "flag")
    assert texts(root, "c-peak") == [f"{peak['closed']:,}"] == ["3,114"]
    gap = [d for d in days if "2016-03-10" <= d["day"] <= "2016-03-23"]
    assert texts(root, "c-gap") == [f"10 to 23 Mar: {sum(d['closed'] for d in gap)} closed"]
    low = [d for d in days if "2016-03-06" <= d["day"] <= "2016-03-15"]
    worst = max(d["sla_met_pct"] for d in low)
    assert texts(root, "c-flag-low") == [f"flag met on at most {pct(worst)}"]
    assert len(root.findall("rect[@class='c-ink']")) == 1  # only the peak day is emphasised
    # Two lines; busy days are solid points, quiet days faint ones.
    assert len(root.findall("polyline")) == 2
    busy = sum(d["opened"] >= BUSY_DAY_MIN for d in days)
    for colour in ("accent", "warn"):
        assert len(root.findall(f"circle[@class='c-dot-{colour}']")) == busy
        assert len(root.findall(f"circle[@class='c-quiet-{colour}']")) == len(days) - busy
    assert f"and then {peak['closed']:,} were closed on 24 Mar" in page


def test_flag_check_table_shows_matching_over_incidents(page, results):
    checks = records(results["sla_flag_check"])
    rows = html_table(page, "Evidence about what the SLA flag responds to")
    assert len(rows) == len(checks)
    for row, check in zip(rows, checks, strict=True):
        assert row[0] == check["check_name"].replace('"', "&quot;")
        assert row[1] == f"{check['matching']:,}" and row[2] == f"{check['incidents']:,}"
        assert row[3] == pct(100 * check["matching"] / check["incidents"])


def test_weekly_resolution_chart_matches_the_data(page, results, periods):
    weeks = records(results["weekly_resolution"])
    root = svg(page, "resolution")
    assert len(root.findall("rect[@class='c-accent']")) == len(weeks)
    assert texts(root, "c-median") == [f"{w['median_resolve_hours']:,.1f}" for w in weeks]
    assert texts(root, "c-small") == [pct(w["resolved_within_24h_pct"]) for w in weeks]
    overall = periods[("Overall", "All incidents")]
    assert pct(overall["march_within_24h_pct"]) in page and "against 63.6% in May" in page
    assert "30 incidents have a number below INC0000100" in page
    assert "The log appears to begin when this system went live" in page


def test_priority_chart_has_both_speed_measures_and_both_months(page, results, periods):
    root = svg(page, "priority")
    values = texts(root, "c-value")
    for row in records(results["sla_by_priority"]):
        month = periods[("Priority", row["priority"])]
        assert f"{pct(row['resolved_within_4h_pct'])}within 4 h" in values
        assert f"{pct(row['resolved_within_24h_pct'])}within 24 h" in values
        assert f"{row['incidents']:,}" in values
        assert pct(month["march_within_24h_pct"]) in values
        assert pct(month["may_within_24h_pct"]) in values
    assert "The pattern holds in both months" in page
    assert "There are only 270 Critical incidents" in page


def test_handover_tables_and_sentences_are_computed(page, results, periods):
    reassigned = html_table(page, "Resolution time by number of reassignments")
    for row, source in zip(reassigned, records(results["reassignment_cost"]), strict=True):
        month = periods[("Times reassigned", source["reassignments"])]
        assert row[0] == source["reassignments"]
        assert row[3] == pct(source["resolved_within_24h_pct"])
        assert row[4:] == [pct(month["march_within_24h_pct"]), pct(month["may_within_24h_pct"])]

    paths = records(results["handling_paths"])
    incidents, slow = sum(p["incidents"] for p in paths), sum(p["slow_incidents"] for p in paths)
    rows = html_table(page, "Slow incidents by handling path")
    assert [r[-1] for r in rows] == [pct(100 * p["slow_incidents"] / slow) for p in paths]
    direct = next(
        p for p in paths if (p["handling"], p["waiting"]) == ("Not reassigned", "No wait on caller")
    )
    others = pct(100 * (incidents - direct["incidents"]) / incidents)
    others_slow = pct(100 * (slow - direct["slow_incidents"]) / slow)
    sentence = (
        f"The other three paths are {others} of incidents and {others_slow} of the slow ones."
    )
    assert sentence in page
    assert (others, others_slow) == ("56.3%", "84.3%")

    groups = sorted(records(results["first_assignment"]), key=lambda g: -g["incidents"])
    first = html_table(page, "Routing at intake by first group assigned")
    assert len(first) == FIRST_GROUP_TOP == 6
    assert [(r[0], r[3]) for r in first] == [
        (g["first_group"], pct(g["reassigned_pct"])) for g in groups[:FIRST_GROUP_TOP]
    ]
    yes, no = periods[("Waited on caller", "Yes")], periods[("Waited on caller", "No")]
    assert (
        f"In March it is {pct(yes['march_within_24h_pct'])} against "
        f"{pct(no['march_within_24h_pct'])}, in May {pct(yes['may_within_24h_pct'])} against "
        f"{pct(no['may_within_24h_pct'])}." in page
    )
    assert "This is an association, not proof of cause" in page


def test_pareto_table_uses_resolution_measures(page, results):
    rows = html_table(page, "The 12 largest categories")
    source = records(results["category_pareto"])[:12]
    for row, category in zip(rows, source, strict=True):
        assert row[0] == category["category"]
        assert row[4] == pct(category["resolved_within_24h_pct"])
        assert row[5] == f"{category['over_24h']:,}"


def test_repeat_issue_tables_hold_only_rows_of_the_right_kind(page, results):
    issues = records(results["recurring_issues"])
    kind = {(r["category"], r["symptom"]): r["specific_symptom"] for r in issues}
    specific = html_table(page, "Repeat issues with a specific symptom, by incident count")
    unspecific = html_table(page, "Repeat issues with no usable symptom, by total hours open")
    assert len(specific) == len(unspecific) == REPEAT_TOP == 8
    assert all(kind[(row[0], row[1])] == 1 for row in specific)
    assert all(kind[(row[0], row[1])] == 0 for row in unspecific)
    by_count = sorted((r for r in issues if r["specific_symptom"]), key=lambda r: -r["incidents"])
    assert [(r[0], r[1], r[2]) for r in specific] == [
        (r["category"], r["symptom"], f"{r['incidents']:,}") for r in by_count[:REPEAT_TOP]
    ]
    by_hours = sorted(
        (r for r in issues if not r["specific_symptom"]), key=lambda r: -r["total_resolve_hours"]
    )
    assert [(r[0], r[1], r[-1]) for r in unspecific] == [
        (r["category"], r["symptom"], f"{r['total_resolve_hours']:,.0f}")
        for r in by_hours[:REPEAT_TOP]
    ]
    assert any(row[1] == "(not recorded)" for row in unspecific)


def test_group_table_shows_speed_not_the_flag(page, results):
    rows = html_table(page, "Resolver groups with 200 or more incidents")
    source = sorted(records(results["group_performance"]), key=lambda g: -g["incidents"])
    assert [(r[0], r[3]) for r in rows] == [
        (g["assignment_group"], pct(g["resolved_within_24h_pct"])) for g in source
    ]


def test_weekly_backlog_chart_stops_at_the_end_of_the_dense_period(page, results):
    weeks = [w for w in records(results["weekly_backlog"]) if w["week_end"] <= LAST_CHARTED_WEEK]
    assert 0 < len(weeks) < len(results["weekly_backlog"]["rows"])
    assert len(svg(page, "weekly").findall("circle")) == len(weeks)
    assert "Weeks after 5 Jun 2016 are left out" in page
    assert "The log starts empty" in page


def test_heatmap_prints_all_168_cells_and_the_grand_total(page, kpi):
    root = svg(page, "arrivals")
    assert len(texts(root, "c-cell")) == 7 * 24
    assert any(t.text == f"{kpi['incidents']:,}" for t in root.findall("text"))
    assert "the log does not state a time zone" in page


def test_limits_cover_the_agreed_caveats(page):
    limits = page.split('<ul class="limits"')[1].split("</ul>")[0]
    for phrase in (
        "measures closure, not resolution",
        "9-day open-to-close rule for Moderate priority is inferred",
        "are associations",
        "anonymised by the publisher",
        "dense only from March to May 2016",
    ):
        assert phrase in limits, phrase


def test_dashboard_follows_the_data_when_it_changes(results):
    changed = copy.deepcopy(results)
    index = changed["kpi_summary"]["columns"].index("resolved_within_24h_pct")
    changed["kpi_summary"]["rows"][0][index] = 12.3
    assert "<dd>12.3%</dd>" in render_dashboard(changed)


def test_dashboard_escapes_labels_from_the_data(results):
    changed = copy.deepcopy(results)
    changed["category_pareto"]["rows"][0][1] = "R&D <apps>"
    page = render_dashboard(changed)
    assert "R&amp;D &lt;apps&gt;" in page and "<apps>" not in page
    for chart in svgs(page):
        ET.fromstring(chart)


# -------------------------------------------------------------------- workbook


def test_workbook_has_the_expected_sheets(book):
    assert book.sheetnames == [
        "Summary",
        "SLA flag check",
        "Daily",
        "Weekly resolution",
        "Priority",
        "Reassignment",
        "Handling paths",
        "First assignment",
        "Category Pareto",
        "Repeat issues",
        "Weekly backlog",
        "Arrivals by hour",
        "Resolver groups",
        "Contact channel",
        "Period check",
        "Monthly",
        "Data quality",
    ]
    assert book.sheetnames == ["Summary", *SHEET_ORDER]
    assert all(len(name) <= 31 for name in book.sheetnames)


def test_charts_are_on_the_right_sheets(book):
    charts = {sheet.title: len(sheet._charts) for sheet in book if sheet._charts}
    assert charts == {
        "Daily": 2,
        "Weekly resolution": 1,
        "Priority": 1,
        "Reassignment": 1,
        "Category Pareto": 1,
        "Weekly backlog": 1,
    }


def test_summary_values_equal_the_results(book, kpi):
    sheet = book["Summary"]
    assert sheet["A1"].value == "IT incident analysis"
    assert "CC BY 4.0" in sheet["A3"].value
    rows = [r for r in sheet.iter_rows(min_row=6, max_row=20) if r[1].value is not None]
    cells = {row[0].value: row[1] for row in rows}
    notes = {row[0].value: row[2].value for row in rows}
    labels = [row[0].value for row in rows]
    assert cells["Incidents"].value == kpi["incidents"]
    assert cells["Incidents"].number_format == "#,##0"
    assert cells["Median resolve (h)"].value == kpi["median_resolve_hours"]
    assert cells["Median resolve (h)"].number_format == "#,##0.0"
    assert cells["90th percentile resolve (h)"].value == kpi["p90_resolve_hours"]
    assert cells["Mean resolve (h)"].value == kpi["mean_resolve_hours"]
    assert notes["Mean resolve (h)"] == "Far above the median: the distribution is skewed"
    for label, key in [
        ("Resolved within 24 hours", "resolved_within_24h_pct"),
        ("Reassigned at least once", "reassigned_pct"),
        ("Reopened", "reopened_pct"),
        ("First-touch resolution", "first_touch_pct"),
        ("SLA flag met", "sla_met_pct"),
    ]:
        assert cells[label].value == pytest.approx(kpi[key] / 100)
        assert 0 <= cells[label].value <= 1
        assert cells[label].number_format == "0.0%"
    # The flag is listed last, with a warning, and never as "SLA met".
    assert labels.index("SLA flag met") == len(labels) - 1
    assert notes["SLA flag met"] == "See sheet SLA flag check: not a speed measure"
    assert "SLA met" not in labels


def test_workbook_never_calls_the_flag_a_service_level(book):
    for sheet in book:
        for row in sheet.iter_rows(values_only=True):
            for value in row:
                if isinstance(value, str):
                    assert "stable period" not in value.lower(), sheet.title
                    assert "SLA missed" not in value and "SLA met" not in value, sheet.title


def test_percentages_are_stored_as_fractions(book, results):
    sheet = book["Priority"]
    source = records(results["sla_by_priority"])
    rows = table(sheet)
    assert [r["Priority"] for r in rows] == [s["priority"] for s in source]
    for row, expected in zip(rows, source, strict=True):
        assert row["Resolved within 4 h"] == pytest.approx(expected["resolved_within_4h_pct"] / 100)
        assert row["Resolved within 24 h"] == pytest.approx(
            expected["resolved_within_24h_pct"] / 100
        )
        assert row["Incidents"] == expected["incidents"]
        assert row["Median resolve (h)"] == expected["median_resolve_hours"]
    headers = [cell.value for cell in sheet[HEADER_ROW]]
    cell = sheet.cell(row=HEADER_ROW + 1, column=headers.index("Resolved within 24 h") + 1)
    assert cell.number_format == "0.0%"
    for name in ("Reassignment", "Category Pareto", "Resolver groups", "Handling paths"):
        assert all(0 <= r["Resolved within 24 h"] <= 1 for r in table(book[name])), name


def test_flag_check_sheet_computes_the_share(book, results):
    rows = table(book["SLA flag check"])
    source = records(results["sla_flag_check"])
    for row, check in zip(rows, source, strict=True):
        assert (row["Matching"], row["Incidents"]) == (check["matching"], check["incidents"])
        assert row["Share matching"] == pytest.approx(
            check["matching"] / check["incidents"], abs=1e-6
        )


def test_daily_weekly_and_period_sheets_equal_the_results(book, results, periods):
    daily = table(book["Daily"])
    source = records(results["daily_service_level"])
    assert [r["Day"] for r in daily] == [s["day"] for s in source]
    for row, expected in zip(daily, source, strict=True):
        assert row["Closed that day"] == expected["closed"]
        assert row["SLA flag met"] == pytest.approx(expected["sla_met_pct"] / 100)
        assert row["Resolved within 24 h"] == pytest.approx(
            expected["resolved_within_24h_pct"] / 100
        )
    weekly = table(book["Weekly resolution"])
    assert [r["Median resolve (h)"] for r in weekly] == [
        w["median_resolve_hours"] for w in records(results["weekly_resolution"])
    ]
    check = table(book["Period check"])
    assert len(check) == len(periods)
    for row in check:
        expected = periods[(row["Measure"], row["Group"])]
        assert row["Incidents, March"] == expected["march_incidents"]
        assert row["Resolved within 24 h, May"] == pytest.approx(
            expected["may_within_24h_pct"] / 100
        )


def test_repeat_issues_sheet_flags_specific_symptoms(book, results):
    rows = table(book["Repeat issues"])
    source = {(r["category"], r["symptom"]): r for r in records(results["recurring_issues"])}
    assert len(rows) == len(source)
    assert {r["Specific symptom"] for r in rows} == {"Yes", "No"}
    for row in rows:
        flagged = source[(row["Category"], row["Symptom"])]["specific_symptom"]
        assert row["Specific symptom"] == ("Yes" if flagged else "No")
    hours = [r["Total resolve hours"] for r in rows]
    assert hours == sorted(hours, reverse=True)


def test_contact_channel_and_monthly_sheets_carry_their_warnings(book):
    note = book["Contact channel"]["A1"].value
    assert "Warning: Phone is 99.1% of incidents" in note
    assert "do not treat the other months as a trend" in book["Monthly"]["A1"].value


def test_every_data_sheet_is_laid_out_the_same_way(book):
    for name in SHEET_ORDER:
        sheet = book[name]
        assert isinstance(sheet["A1"].value, str) and len(sheet["A1"].value) > 30, name
        assert any(str(merged).startswith("A1:") for merged in sheet.merged_cells.ranges), name
        header = sheet.cell(row=HEADER_ROW, column=1)
        assert header.font.bold and header.border.bottom.style, name
        assert sheet.freeze_panes in (f"A{HEADER_ROW + 1}", f"B{HEADER_ROW + 1}"), name
        assert sheet.auto_filter.ref.startswith(f"A{HEADER_ROW}:"), name
        headers = [cell.value for cell in sheet[HEADER_ROW]]
        assert not any("_" in header for header in headers), name


def test_arrivals_sheet_is_a_weekday_by_hour_grid(book, results, kpi):
    sheet = book["Arrivals by hour"]
    rows = table(sheet)
    assert [r["Weekday"] for r in rows[:7]] == [
        "Monday",
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    ]
    source = {
        (r["weekday"], r["hour"]): r["incidents"] for r in records(results["arrival_heatmap"])
    }
    assert rows[0]["09"] == source[(1, 9)]
    assert rows[6]["23"] == source[(7, 23)]
    assert rows[7]["Weekday"] == "All days" and rows[7]["Total"] == kpi["incidents"]
    rules = [rule for group in sheet.conditional_formatting for rule in group.rules]
    assert [rule.type for rule in rules] == ["colorScale"]


# ------------------------------------------------------------- empty results


@pytest.mark.parametrize(
    "name",
    ["kpi_summary", "sla_flag_check", "daily_service_level", "weekly_resolution"]
    + ["handling_paths", "arrival_heatmap"],
)
def test_an_empty_result_is_a_clear_error_not_a_broken_report(results, tmp_path, name):
    broken = copy.deepcopy(results)
    broken[name]["rows"] = []
    for build, filename in ((build_dashboard, "d.html"), (build_workbook, "w.xlsx")):
        with pytest.raises(ReportError, match=f"'{name}' is missing or has no rows"):
            build(broken, tmp_path / filename)
        assert not (tmp_path / filename).exists()


def test_a_missing_result_is_the_same_error(results, tmp_path):
    broken = {k: v for k, v in results.items() if k != "period_check"}
    for build in (build_dashboard, build_workbook):
        with pytest.raises(ReportError, match="'period_check' is missing"):
            build(broken, Path(tmp_path / "out"))
