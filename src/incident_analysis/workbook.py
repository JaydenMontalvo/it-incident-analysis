"""Build reports/incident_kpis.xlsx: the query results as a formatted Excel workbook.

One "Summary" sheet with the headline figures and caveats, then one sheet per
analysis. Percentages are stored as fractions with a percent number format, so
they sort, filter and chart correctly in Excel.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .dashboard import (
    LAST_CHARTED_WEEK,
    PARETO_TOP,
    SOURCE_LINE,
    WEEKDAYS,
    arrival_grid,
    caveats,
    charted_weeks,
    fmt_date,
    fmt_int,
    rows_of,
    share,
)

ACCENT = "2F5F96"
SECOND = "A3ADB8"
WARN = "B9502A"
INK = "1B2026"
MUTED = "59636E"

FORMATS = {
    "text": "General",
    "int": "#,##0",
    "hours": "#,##0.0",
    "pct": "0.0%",
    "ratio": "0.00",
    "yesno": "General",
}
HEADER_ROW = 3  # row 1 holds the sheet description, row 2 is blank

TITLE_FONT = Font(bold=True, size=14, color=INK)
HEAD_FONT = Font(bold=True, color=ACCENT)
NOTE_FONT = Font(color=MUTED)
LINK_FONT = Font(color=ACCENT, underline="single")
HEAD_BORDER = Border(bottom=Side(style="medium", color=ACCENT))
WRAP = Alignment(wrap_text=True, vertical="top")


@dataclass(frozen=True)
class Column:
    """One table column: the result key it reads, its header, and how to store the value."""

    key: str
    header: str
    kind: str = "text"  # one of FORMATS

    def value(self, row: dict):
        raw = row[self.key]
        if self.kind == "yesno":
            return "Yes" if raw else "No"
        if raw is not None and self.kind == "pct":
            return round(raw / 100, 6)  # results hold 63.4; Excel wants 0.634 as a percent
        return raw


@dataclass(frozen=True)
class Sheet:
    title: str
    result: str
    description: str
    columns: tuple[Column, ...]


INCIDENTS = Column("incidents", "Incidents", "int")
MEDIAN = Column("median_resolve_hours", "Median resolve (h)", "hours")
P90 = Column("p90_resolve_hours", "90th percentile (h)", "hours")
WITHIN_24H = Column("resolved_within_24h_pct", "Resolved within 24 h", "pct")
FLAG_MET = Column("sla_met_pct", "SLA flag met", "pct")

SHEETS = (
    Sheet(
        "SLA flag check",
        "sla_flag_check",
        "Evidence that the SLA flag is decided at closure, which is automatic, and so does not "
        "measure how fast incidents were resolved. Share matching is matching divided by "
        "incidents.",
        (
            Column("step", "Step", "int"),
            Column("check_name", "Check"),
            Column("matching", "Matching", "int"),
            INCIDENTS,
            Column("matching_pct", "Share matching", "pct"),
            Column("note", "What it is a share of, and what it shows"),
        ),
    ),
    Sheet(
        "Daily",
        "daily_service_level",
        "By day, 1 March to 31 May 2016: incidents opened, the share of them resolved within 24 "
        "hours, the share with the SLA flag met, and incidents closed that day. The flag "
        "follows closures, not speed.",
        (
            Column("day", "Day"),
            Column("opened", "Opened", "int"),
            WITHIN_24H,
            FLAG_MET,
            Column("closed", "Closed that day", "int"),
        ),
    ),
    Sheet(
        "Weekly resolution",
        "weekly_resolution",
        "Resolution speed by the week an incident was opened. The SLA flag column is kept only "
        "for comparison: it is not a speed measure.",
        (
            Column("week_end", "Week ending"),
            Column("opened", "Opened", "int"),
            MEDIAN,
            WITHIN_24H,
            FLAG_MET,
        ),
    ),
    Sheet(
        "Priority",
        "sla_by_priority",
        "Resolution speed at each priority. Higher priorities are resolved more slowly; there "
        "are few Critical and High incidents.",
        (
            Column("priority", "Priority"),
            INCIDENTS,
            Column("share_pct", "Share of incidents", "pct"),
            Column("resolved_within_4h_pct", "Resolved within 4 h", "pct"),
            WITHIN_24H,
            MEDIAN,
            P90,
        ),
    ),
    Sheet(
        "Reassignment",
        "reassignment_cost",
        "Incidents grouped by how many times they were reassigned. An association, not proof "
        "that reassignment causes the delay.",
        (
            Column("reassignments", "Times reassigned"),
            INCIDENTS,
            Column("share_pct", "Share of incidents", "pct"),
            MEDIAN,
            P90,
            WITHIN_24H,
        ),
    ),
    Sheet(
        "Handling paths",
        "handling_paths",
        "Every incident with a resolution time falls into one of four paths. Slow means more "
        "than 24 hours to resolve; share of slow incidents adds up to 100%.",
        (
            Column("handling", "Handling"),
            Column("waiting", "Waiting"),
            INCIDENTS,
            Column("share_of_incidents_pct", "Share of incidents", "pct"),
            WITHIN_24H,
            Column("slow_incidents", "Slow incidents", "int"),
            Column("share_of_slow_pct", "Share of slow incidents", "pct"),
        ),
    ),
    Sheet(
        "First assignment",
        "first_assignment",
        "Routing at intake: for each group that was first assigned at least 300 incidents, how "
        "many were later reassigned and how many it closed itself.",
        (
            Column("first_group", "First group assigned"),
            INCIDENTS,
            Column("share_pct", "Share of incidents", "pct"),
            Column("reassigned", "Later reassigned (count)", "int"),
            Column("reassigned_pct", "Later reassigned", "pct"),
            Column("closed_by_same_group_pct", "Closed by same group", "pct"),
        ),
    ),
    Sheet(
        "Category Pareto",
        "category_pareto",
        "Categories from largest to smallest with the running share of all incidents. "
        f"The chart shows the top {PARETO_TOP}. Category labels were anonymised by the publisher.",
        (
            Column("rank", "Rank", "int"),
            Column("category", "Category"),
            INCIDENTS,
            Column("share_pct", "Share of incidents", "pct"),
            Column("cumulative_pct", "Cumulative share", "pct"),
            WITHIN_24H,
            Column("over_24h", "Took over 24 h (count)", "int"),
            MEDIAN,
        ),
    ),
    Sheet(
        "Repeat issues",
        "recurring_issues",
        "The same symptom in the same category logged at least 50 times, ranked by total "
        "resolution hours. Specific symptom is No for the catch-all code and for incidents "
        "with no symptom recorded.",
        (
            Column("category", "Category"),
            Column("symptom", "Symptom"),
            Column("specific_symptom", "Specific symptom", "yesno"),
            INCIDENTS,
            Column("problem_linked", "Problem-linked (count)", "int"),
            Column("problem_linked_pct", "Problem-linked", "pct"),
            MEDIAN,
            WITHIN_24H,
            Column("total_resolve_hours", "Total resolve hours", "int"),
            Column("opened_span_days", "Days from first to last", "int"),
        ),
    ),
    Sheet(
        "Weekly backlog",
        "weekly_backlog",
        "Incidents opened and resolved each week and the number still open at the week end. "
        f"The chart stops at the week ending {fmt_date(LAST_CHARTED_WEEK)}: the extract holds "
        "almost no incidents opened after May 2016.",
        (
            Column("week_end", "Week ending"),
            Column("opened", "Opened", "int"),
            Column("resolved", "Resolved", "int"),
            Column("open_at_week_end", "Open at week end", "int"),
        ),
    ),
    Sheet(
        "Resolver groups",
        "group_performance",
        "Groups holding 200 or more incidents at closure. Groups handle different work, so "
        "compare with care. Group labels were anonymised by the publisher.",
        (
            Column("assignment_group", "Group"),
            INCIDENTS,
            MEDIAN,
            WITHIN_24H,
            Column("avg_reassignments", "Average reassignments", "ratio"),
            Column("reopened_pct", "Reopened", "pct"),
        ),
    ),
    Sheet(
        "Contact channel",
        "contact_channel",
        "How incidents reach the service desk.",
        (
            Column("contact_type", "Contact channel"),
            INCIDENTS,
            Column("share_pct", "Share of incidents", "pct"),
        ),
    ),
    Sheet(
        "Period check",
        "period_check",
        "The main comparisons repeated within March 2016 alone and within May 2016 alone, to "
        "show they are not just the change over time.",
        (
            Column("measure", "Measure"),
            Column("grouping", "Group"),
            Column("march_incidents", "Incidents, March", "int"),
            Column("march_within_24h_pct", "Resolved within 24 h, March", "pct"),
            Column("may_incidents", "Incidents, May", "int"),
            Column("may_within_24h_pct", "Resolved within 24 h, May", "pct"),
        ),
    ),
    Sheet(
        "Monthly",
        "monthly_trend",
        "Volume and median resolve time by month opened. Only March to May 2016 hold enough "
        "incidents to read; do not treat the other months as a trend.",
        (
            Column("month", "Month"),
            Column("opened", "Opened", "int"),
            Column("resolved", "Resolved", "int"),
            MEDIAN,
        ),
    ),
    Sheet(
        "Data quality",
        "data_quality",
        "Checks on the loaded data. Each row is one check with the number of incidents or "
        "events affected.",
        (
            Column("check_name", "Check"),
            Column("affected", "Count", "int"),
            Column("note", "What it means"),
        ),
    ),
)
ARRIVALS_TITLE = "Arrivals by hour"
SHEET_ORDER = (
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
    ARRIVALS_TITLE,
    "Resolver groups",
    "Contact channel",
    "Period check",
    "Monthly",
    "Data quality",
)

RESOLVED_NOTE = "Of incidents with a resolution time"
# Summary sheet: (label, kpi_summary key, number format kind, note)
HEADLINE = (
    ("Incidents", "incidents", "int", "One row per incident"),
    ("Median resolve (h)", "median_resolve_hours", "hours", "Half of incidents took less"),
    ("90th percentile resolve (h)", "p90_resolve_hours", "hours", "One in ten took longer"),
    (
        "Mean resolve (h)",
        "mean_resolve_hours",
        "hours",
        "Far above the median: the distribution is skewed",
    ),
    ("Resolved within 24 hours", "resolved_within_24h_pct", "pct", RESOLVED_NOTE),
    ("Reassigned at least once", "reassigned_pct", "pct", ""),
    ("Reassigned twice or more", "bounced_pct", "pct", ""),
    ("Reopened", "reopened_pct", "pct", "Reopened after being resolved"),
    ("First-touch resolution", "first_touch_pct", "pct", "Never reassigned and never reopened"),
    ("Re-categorised", "recategorised_pct", "pct", "Final category differs from the first"),
    ("Knowledge article used", "knowledge_used_pct", "pct", ""),
    ("Linked to a problem record", "problem_linked_pct", "pct", ""),
    ("SLA flag met", "sla_met_pct", "pct", "See sheet SLA flag check: not a speed measure"),
)


# ----------------------------------------------------------------------- helpers


def _set_widths(sheet: Worksheet, widths: list[float]) -> None:
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def _shown(value, kind: str) -> str:
    """Roughly what Excel will display, to size the column."""
    if value is None:
        return ""
    if kind == "int":
        return f"{value:,.0f}"
    if kind == "hours":
        return f"{value:,.1f}"
    if kind == "pct":
        return f"{value * 100:.1f}%"
    return str(value)


def _describe(sheet: Worksheet, description: str, last_column: int, width: float) -> None:
    """Row 1: the one-line description, merged across the table."""
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_column)
    cell = sheet.cell(row=1, column=1, value=description)
    cell.font = NOTE_FONT
    cell.alignment = WRAP
    lines = max(1, -(-len(description) // max(int(width), 1)))
    sheet.row_dimensions[1].height = 15 * lines + 3


def _write_header(sheet: Worksheet, headers: list[str], numeric: list[bool]) -> None:
    for index, header in enumerate(headers, start=1):
        cell = sheet.cell(row=HEADER_ROW, column=index, value=header)
        cell.font = HEAD_FONT
        cell.border = HEAD_BORDER
        cell.alignment = Alignment(
            horizontal="right" if numeric[index - 1] else "left", vertical="bottom", wrap_text=True
        )
    sheet.row_dimensions[HEADER_ROW].height = 32
    sheet.freeze_panes = sheet.cell(row=HEADER_ROW + 1, column=1)


def _page_setup(sheet: Worksheet) -> None:
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = f"{HEADER_ROW}:{HEADER_ROW}"


def _write_table(sheet: Worksheet, spec: Sheet, rows: list[dict]) -> int:
    """Description, header and data rows. Returns the last data row number."""
    headers = [column.header for column in spec.columns]
    numeric = [column.kind != "text" for column in spec.columns]
    widths = [min(max(len(h) * 0.62 + 4, 11), 24) for h in headers]
    for offset, row in enumerate(rows, start=1):
        for index, column in enumerate(spec.columns, start=1):
            value = column.value(row)
            cell = sheet.cell(row=HEADER_ROW + offset, column=index, value=value)
            cell.number_format = FORMATS[column.kind]
            if column.kind == "text":
                cell.alignment = Alignment(wrap_text=True, vertical="top")
            widths[index - 1] = max(widths[index - 1], len(_shown(value, column.kind)) + 3)
    widths = [min(width, 60) for width in widths]
    _set_widths(sheet, widths)
    _describe(sheet, spec.description, len(headers), sum(widths))
    _write_header(sheet, headers, numeric)
    last_row = HEADER_ROW + len(rows)
    sheet.auto_filter.ref = f"A{HEADER_ROW}:{get_column_letter(len(headers))}{last_row}"
    _page_setup(sheet)
    return last_row


def _column_index(spec: Sheet, key: str) -> int:
    return next(i for i, column in enumerate(spec.columns, start=1) if column.key == key)


def _style_bars(chart: BarChart, colours: list[str]) -> None:
    for series, colour in zip(chart.series, colours, strict=True):
        series.graphicalProperties.solidFill = colour
        series.graphicalProperties.line.solidFill = colour


def _style_line(chart: LineChart, colour: str = INK) -> None:
    for series in chart.series:
        series.graphicalProperties.line.solidFill = colour
        series.graphicalProperties.line.width = 19050  # 1.5 pt in EMU
        series.marker.symbol = "circle"
        series.marker.size = 5
        series.marker.graphicalProperties.solidFill = colour
        series.marker.graphicalProperties.line.solidFill = colour
        series.smooth = False


def _finish_chart(chart, title: str, x_title: str, y_title: str, legend: bool = False) -> None:
    chart.title = title
    chart.x_axis.title = x_title
    chart.y_axis.title = y_title
    # Without this, charts written by openpyxl 3.1 open in Excel with their axes hidden.
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.height, chart.width = 8.5, 17
    if legend:
        chart.legend.position = "b"
    else:
        chart.legend = None


def _bar_chart(
    sheet: Worksheet,
    columns: list[int],
    first_row: int,
    last_row: int,
    category_column: int,
    horizontal: bool = False,
) -> BarChart:
    """A bar chart of the given value columns, header row included for the series names."""
    chart = BarChart()
    chart.type = "bar" if horizontal else "col"
    chart.gapWidth = 60
    for column in columns:
        data = Reference(sheet, min_col=column, min_row=first_row - 1, max_row=last_row)
        chart.add_data(data, titles_from_data=True)
    chart.set_categories(
        Reference(sheet, min_col=category_column, min_row=first_row, max_row=last_row)
    )
    return chart


# ------------------------------------------------------------------------ sheets


def _summary_sheet(book: Workbook, results: dict[str, dict], described: dict[str, str]) -> None:
    sheet = book.active
    sheet.title = "Summary"
    kpi = rows_of(results, "kpi_summary")[0]
    _set_widths(sheet, [30, 16, 62])
    sheet.sheet_view.showGridLines = False

    sheet["A1"] = "IT incident analysis"
    sheet["A1"].font = TITLE_FONT
    sheet["A2"] = (
        f"{fmt_int(kpi['incidents'])} incidents opened {fmt_date(kpi['first_opened'])} "
        f"to {fmt_date(kpi['last_opened'])}"
    )
    sheet["A3"] = SOURCE_LINE
    sheet["A3"].font = NOTE_FONT

    row = 5
    for index, header in enumerate(("Headline figure", "Value", "Note"), start=1):
        cell = sheet.cell(row=row, column=index, value=header)
        cell.font = HEAD_FONT
        cell.border = HEAD_BORDER
        cell.alignment = Alignment(horizontal="right" if index == 2 else "left")
    for label, key, kind, note in HEADLINE:
        row += 1
        value = kpi[key]
        sheet.cell(row=row, column=1, value=label)
        cell = sheet.cell(
            row=row, column=2, value=round(value / 100, 6) if kind == "pct" else value
        )
        cell.number_format = FORMATS[kind]
        sheet.cell(row=row, column=3, value=note).font = NOTE_FONT
        if key == "p90_resolve_hours":
            row += 1
            sheet.cell(row=row, column=1, value="90th percentile resolve (days)")
            cell = sheet.cell(row=row, column=2, value=round(value / 24, 1))
            cell.number_format = FORMATS["hours"]
            sheet.cell(row=row, column=3, value="The same figure in days").font = NOTE_FONT

    def block(start: int, heading: str, lines: list[str]) -> int:
        sheet.cell(row=start, column=1, value=heading).font = HEAD_FONT
        for line in lines:
            start += 1
            sheet.merge_cells(start_row=start, start_column=1, end_row=start, end_column=3)
            cell = sheet.cell(row=start, column=1, value=line)
            cell.alignment = WRAP
            sheet.row_dimensions[start].height = 15 * max(1, -(-len(line) // 100)) + 2
        return start

    row = block(
        row + 2,
        "How to read this",
        [
            "Each sheet after this one holds one analysis: a one-line description in row 1, "
            "then a table with a frozen header and a filter. Charts sit to the right of the "
            "table.",
            "Percentages are stored as fractions with a percent format, so 63.4% is 0.634 in "
            "the cell. Resolution times are in hours.",
            "Every figure comes from the SQL in sql/queries; the workbook is rebuilt by the "
            "incidents build command and should not be edited by hand.",
        ],
    )
    row = block(row + 2, "Limits of the data", caveats(results))

    row += 2
    sheet.cell(row=row, column=1, value="Sheet").font = HEAD_FONT
    sheet.cell(row=row, column=3, value="What it shows").font = HEAD_FONT
    for column in (1, 2, 3):
        sheet.cell(row=row, column=column).border = HEAD_BORDER
    described = {**described, ARRIVALS_TITLE: ARRIVALS_DESCRIPTION}
    for title in SHEET_ORDER:
        row += 1
        link = sheet.cell(row=row, column=1, value=title)
        link.hyperlink = f"#'{title}'!A1"
        link.font = LINK_FONT
        link.alignment = Alignment(vertical="top")
        cell = sheet.cell(row=row, column=3, value=described[title])
        cell.alignment = WRAP
        sheet.row_dimensions[row].height = 15 * max(1, -(-len(described[title]) // 58)) + 2
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True


ARRIVALS_DESCRIPTION = (
    "Incidents opened by weekday (rows) and hour of day (columns, 00 to 23) over the whole "
    "extract. Darker cells are busier."
)


def _arrivals_sheet(book: Workbook, results: dict[str, dict]) -> None:
    sheet = book.create_sheet(ARRIVALS_TITLE)
    grid = arrival_grid(rows_of(results, "arrival_heatmap"))
    headers = ["Weekday"] + [f"{hour:02d}" for hour in range(24)] + ["Total"]
    for offset, (name, counts) in enumerate(zip(WEEKDAYS, grid, strict=True), start=1):
        row = HEADER_ROW + offset
        sheet.cell(row=row, column=1, value=name)
        for hour, count in enumerate(counts):
            sheet.cell(row=row, column=hour + 2, value=count).number_format = FORMATS["int"]
        total = sheet.cell(row=row, column=26, value=sum(counts))
        total.number_format = FORMATS["int"]
        total.font = Font(bold=True)
    last_row = HEADER_ROW + len(WEEKDAYS)
    total_row = last_row + 1
    sheet.cell(row=total_row, column=1, value="All days").font = Font(bold=True)
    for hour in range(24):
        cell = sheet.cell(row=total_row, column=hour + 2, value=sum(day[hour] for day in grid))
        cell.number_format = FORMATS["int"]
        cell.font = Font(bold=True)
    grand = sheet.cell(row=total_row, column=26, value=sum(sum(day) for day in grid))
    grand.number_format = FORMATS["int"]
    grand.font = Font(bold=True)
    for column in range(1, 27):
        sheet.cell(row=total_row, column=column).border = Border(
            top=Side(style="thin", color=MUTED)
        )

    widths = [13.0] + [6.5] * 24 + [9.0]
    _set_widths(sheet, widths)
    _describe(sheet, ARRIVALS_DESCRIPTION, len(headers), sum(widths))
    _write_header(sheet, headers, [False] + [True] * 25)
    sheet.row_dimensions[HEADER_ROW].height = 18
    sheet.freeze_panes = sheet.cell(row=HEADER_ROW + 1, column=2)
    sheet.auto_filter.ref = f"A{HEADER_ROW}:Z{last_row}"
    sheet.conditional_formatting.add(
        f"B{HEADER_ROW + 1}:Y{last_row}",
        ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max", end_color="7FA3CC"),
    )
    _page_setup(sheet)


def _line_chart(
    sheet: Worksheet, columns: list[int], last_row: int, colours: list[str], skip: int = 1
) -> LineChart:
    """A line chart of the given value columns against column A."""
    chart = LineChart()
    for column in columns:
        data = Reference(sheet, min_col=column, min_row=HEADER_ROW, max_row=last_row)
        chart.add_data(data, titles_from_data=True)
    chart.set_categories(Reference(sheet, min_col=1, min_row=HEADER_ROW + 1, max_row=last_row))
    for series, colour in zip(chart.series, colours, strict=True):
        series.graphicalProperties.line.solidFill = colour
        series.graphicalProperties.line.width = 19050  # 1.5 pt in EMU
        series.marker.symbol = "circle"
        series.marker.size = 3
        series.marker.graphicalProperties.solidFill = colour
        series.marker.graphicalProperties.line.solidFill = colour
        series.smooth = False
    chart.y_axis.scaling.min, chart.y_axis.scaling.max = 0, 1
    chart.y_axis.number_format = "0%"
    chart.x_axis.tickLblSkip = skip
    return chart


def _percent_axis(chart) -> None:
    chart.y_axis.scaling.min, chart.y_axis.scaling.max = 0, 1
    chart.y_axis.number_format = "0%"


def _add_charts(sheet: Worksheet, spec: Sheet, rows: list[dict], results: dict[str, dict]) -> None:
    first, last = HEADER_ROW + 1, HEADER_ROW + len(rows)
    anchor = f"{get_column_letter(len(spec.columns) + 2)}{HEADER_ROW}"
    below = f"{get_column_letter(len(spec.columns) + 2)}{HEADER_ROW + 19}"
    within = _column_index(spec, WITHIN_24H.key) if WITHIN_24H in spec.columns else 0

    if spec.title == "Daily":
        chart = _line_chart(
            sheet, [within, _column_index(spec, "sla_met_pct")], last, [ACCENT, WARN], skip=7
        )
        _finish_chart(
            chart,
            "Resolved within 24 hours and SLA flag met, by opening day",
            "Day opened",
            "Share of incidents opened that day (%)",
            legend=True,
        )
        chart.width = 26
        sheet.add_chart(chart, anchor)
        chart = _bar_chart(sheet, [_column_index(spec, "closed")], first, last, 1)
        _style_bars(chart, [SECOND])
        _finish_chart(chart, "Incidents closed per day", "Day closed", "Incidents closed")
        chart.y_axis.number_format = "#,##0"
        chart.x_axis.tickLblSkip = 7
        chart.gapWidth = 20
        chart.width = 26
        sheet.add_chart(chart, below)

    elif spec.title == "Weekly resolution":
        chart = _line_chart(sheet, [within], last, [ACCENT])
        _finish_chart(
            chart,
            "Resolved within 24 hours, by opening week",
            "Week ending (Sunday)",
            "Resolved within 24 hours (% of incidents)",
        )
        chart.width = 22
        sheet.add_chart(chart, anchor)

    elif spec.title == "Priority":
        chart = _bar_chart(
            sheet, [_column_index(spec, "resolved_within_4h_pct"), within], first, last, 1
        )
        _style_bars(chart, [ACCENT, SECOND])
        _finish_chart(
            chart,
            "Resolved within 4 and 24 hours, by priority",
            "Priority",
            "Share of incidents (%)",
            legend=True,
        )
        _percent_axis(chart)
        sheet.add_chart(chart, anchor)

    elif spec.title == "Reassignment":
        chart = _bar_chart(sheet, [within], first, last, 1)
        _style_bars(chart, [ACCENT])
        _finish_chart(
            chart,
            "Resolved within 24 hours, by times reassigned",
            "Times reassigned",
            "Resolved within 24 hours (% of incidents)",
        )
        _percent_axis(chart)
        sheet.add_chart(chart, anchor)

    elif spec.title == "Category Pareto":
        last = HEADER_ROW + min(PARETO_TOP, len(rows))
        category = _column_index(spec, "category")
        chart = _bar_chart(sheet, [_column_index(spec, "incidents")], first, last, category)
        _style_bars(chart, [ACCENT])
        _finish_chart(
            chart,
            f"Top {last - HEADER_ROW} categories with cumulative share",
            "Category, largest first",
            "Incidents",
            legend=True,
        )
        chart.y_axis.number_format = "#,##0"
        line = LineChart()
        cumulative = _column_index(spec, "cumulative_pct")
        line.add_data(
            Reference(sheet, min_col=cumulative, min_row=HEADER_ROW, max_row=last),
            titles_from_data=True,
        )
        _style_line(line)
        line.y_axis.axId = 200
        line.y_axis.title = "Cumulative share of all incidents (%)"
        _percent_axis(line)
        line.y_axis.crosses = "max"
        line.y_axis.majorGridlines = None
        line.y_axis.delete = False
        chart += line
        chart.width = 22
        sheet.add_chart(chart, anchor)

    elif spec.title == "Weekly backlog":
        last = HEADER_ROW + len(charted_weeks(results))
        chart = _bar_chart(
            sheet,
            [_column_index(spec, "opened"), _column_index(spec, "resolved")],
            first,
            last,
            1,
        )
        _style_bars(chart, [ACCENT, SECOND])
        _finish_chart(
            chart,
            f"Weekly workload and backlog to {fmt_date(LAST_CHARTED_WEEK)}",
            "Week ending (Sunday)",
            "Incidents",
            legend=True,
        )
        chart.y_axis.number_format = "#,##0"
        line = LineChart()
        backlog = _column_index(spec, "open_at_week_end")
        line.add_data(
            Reference(sheet, min_col=backlog, min_row=HEADER_ROW, max_row=last),
            titles_from_data=True,
        )
        _style_line(line)
        chart += line
        chart.width = 24
        sheet.add_chart(chart, anchor)


def build_workbook(results: dict[str, dict], path: Path) -> None:
    """Write the workbook for `results` to `path`. Raises ReportError on an empty result."""
    # Read every result before writing anything, so an empty one fails with a clear error.
    tables = {spec.title: rows_of(results, spec.result) for spec in SHEETS}
    rows_of(results, "arrival_heatmap")
    rows_of(results, "kpi_summary")
    tables["Repeat issues"] = sorted(
        tables["Repeat issues"], key=lambda r: r["total_resolve_hours"], reverse=True
    )
    tables["SLA flag check"] = [
        {**row, "matching_pct": share(row["matching"], row["incidents"])}
        for row in tables["SLA flag check"]
    ]

    specs = {spec.title: spec for spec in SHEETS}
    channels = sorted(tables["Contact channel"], key=lambda r: r["incidents"], reverse=True)
    if len(channels) > 1:
        top, total = channels[0], sum(r["incidents"] for r in channels)
        warning = (
            f" Warning: {top['contact_type']} is {share(top['incidents'], total):.1f}% of "
            f"incidents and no other channel has more than {fmt_int(channels[1]['incidents'])}, "
            "so nothing can be concluded about the other channels."
        )
        spec = specs["Contact channel"]
        specs["Contact channel"] = replace(spec, description=spec.description + warning)

    book = Workbook()
    _summary_sheet(book, results, {title: spec.description for title, spec in specs.items()})
    for title in SHEET_ORDER:
        if title == ARRIVALS_TITLE:
            _arrivals_sheet(book, results)
            continue
        spec = specs[title]
        sheet = book.create_sheet(title)
        _write_table(sheet, spec, tables[title])
        _add_charts(sheet, spec, tables[title], results)

    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
