"""Build reports/dashboard.html: one static, self-contained page of the query results.

Every figure on the page is read from the results of the SQL in sql/queries (or
derived from them here). The page has no scripts, no external requests and no
web fonts; the charts are inline SVG drawn by the functions below.
"""

from __future__ import annotations

import math
from datetime import date
from html import escape
from pathlib import Path

from .analysis import records

SOURCE_LINE = "Data: UCI Incident management process enriched event log (ServiceNow), CC BY 4.0"

# The extract is dense from March to May 2016 and almost empty afterwards, so the
# weekly chart stops at the week that ends on this date (the last dense week plus
# the first week of the backlog draining).
LAST_CHARTED_WEEK = "2016-06-05"
DENSE_PERIOD_END = "2016-05"

PARETO_TOP = 12
REPEAT_TOP = 8
FIRST_GROUP_TOP = 6

# Days with fewer incidents opened than this (mostly weekends) are too small to read a
# rate from, so they are drawn faintly and left off the lines.
BUSY_DAY_MIN = 100
# A day belongs to the closure gap if it closed less than this share of the peak day.
GAP_SHARE_OF_PEAK = 0.05

# Names of the data_quality checks that the text refers to.
OUTSIDE_DENSE_CHECK = "Opened outside March to May 2016"
NO_RESOLUTION_CHECK = "No resolution time"
LOW_NUMBER_CHECK = "Incident number below INC0000100"

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


class ReportError(ValueError):
    """A report cannot be built because a query result is missing or empty."""


# --------------------------------------------------------------------------- data


def rows_of(results: dict[str, dict], name: str) -> list[dict]:
    """Rows of one named result as dictionaries; ReportError if it is missing or empty."""
    result = results.get(name)
    if not result or not result.get("rows"):
        raise ReportError(
            f"query result '{name}' is missing or has no rows; "
            "run the queries (incidents build) before building the reports"
        )
    return records(result)


def quality_check(results: dict[str, dict], check_name: str) -> int | None:
    """The 'affected' count of one data-quality check, or None if the check is not there."""
    for row in rows_of(results, "data_quality"):
        if row["check_name"] == check_name:
            return row["affected"]
    return None


def charted_weeks(results: dict[str, dict]) -> list[dict]:
    """Weekly backlog rows up to and including LAST_CHARTED_WEEK."""
    weeks = [w for w in rows_of(results, "weekly_backlog") if w["week_end"] <= LAST_CHARTED_WEEK]
    if not weeks:
        raise ReportError(
            f"query result 'weekly_backlog' has no weeks ending on or before {LAST_CHARTED_WEEK}"
        )
    return weeks


def period_check(results: dict[str, dict], measure: str) -> dict[str, dict]:
    """Rows of period_check for one measure, keyed by grouping."""
    return {r["grouping"]: r for r in rows_of(results, "period_check") if r["measure"] == measure}


def flag_step(days: list[dict]) -> tuple[dict, dict, list[dict]]:
    """The largest day-to-day change in SLA flag met % between consecutive busy days.

    Returns (day before, day after, run): run is the unbroken stretch of days ending at
    the day before whose rate sits on the same side of the step's midpoint.
    """
    busy = [d for d in days if d["opened"] >= BUSY_DAY_MIN]
    if len(busy) < 2:
        raise ReportError(
            f"query result 'daily_service_level' has fewer than two days with {BUSY_DAY_MIN} "
            "or more incidents"
        )
    before, after = max(
        zip(busy, busy[1:], strict=False),
        key=lambda pair: abs(pair[1]["sla_met_pct"] - pair[0]["sla_met_pct"]),
    )
    midpoint = (before["sla_met_pct"] + after["sla_met_pct"]) / 2
    low = before["sla_met_pct"] < midpoint
    end = days.index(before)
    start = end
    while start > 0 and (days[start - 1]["sla_met_pct"] < midpoint) == low:
        start -= 1
    return before, after, days[start : end + 1]


def closure_gap(days: list[dict]) -> tuple[dict, list[dict]]:
    """(the day with most closures, the run of near-empty days straight before it)."""
    peak = max(days, key=lambda d: d["closed"])
    end = days.index(peak)
    start = end
    while start > 0 and days[start - 1]["closed"] < GAP_SHARE_OF_PEAK * peak["closed"]:
        start -= 1
    return peak, days[start:end]


def repeat_issues(results: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """(specific symptoms by incident count, no usable symptom by total hours), top rows."""
    rows = rows_of(results, "recurring_issues")
    specific = sorted(
        (r for r in rows if r["specific_symptom"]), key=lambda r: r["incidents"], reverse=True
    )
    unspecific = sorted(
        (r for r in rows if not r["specific_symptom"]),
        key=lambda r: r["total_resolve_hours"],
        reverse=True,
    )
    return specific[:REPEAT_TOP], unspecific[:REPEAT_TOP]


def span(first: str, last: str) -> str:
    """'2016-03-06', '2016-03-15' -> '6 to 15 Mar'."""
    start = str(int(first[8:])) if first[:7] == last[:7] else fmt_date(first, False)
    return f"{start} to {fmt_date(last, False)}"


def share(part: float, whole: float) -> float:
    """part as a percentage of whole (0 when whole is 0)."""
    return 100.0 * part / whole if whole else 0.0


def caveats(results: dict[str, dict]) -> list[str]:
    """The limits a reader needs to keep in mind, with their figures taken from the results."""
    kpi = rows_of(results, "kpi_summary")[0]
    example = rows_of(results, "category_pareto")[0]["category"]
    notes = [
        "The SLA flag (made_sla) measures closure, not resolution. It is set when an incident "
        "is closed, and closure is an automatic step some days after the fix, so it is shown "
        "only in the section that explains this. Speed is measured from opening to resolution."
    ]
    rule = next((r for r in rows_of(results, "sla_flag_check") if r["step"] == 3), None)
    if rule:
        notes.append(
            "The SLA targets are not in the data. The 9-day open-to-close rule for Moderate "
            f"priority is inferred: it reproduces the flag for {fmt_int(rule['matching'])} of "
            f"{fmt_int(rule['incidents'])} incidents, but it is not documented."
        )
    notes.append(
        "Reassignment and waiting-on-caller figures are associations. They show which "
        "incidents were slow, not what made them slow."
    )
    notes.append(
        "Categories, symptoms, resolver groups and people were anonymised by the publisher. "
        f'Labels such as "{example}" are shown as they are and cannot be mapped to real services.'
    )

    outside = quality_check(results, OUTSIDE_DENSE_CHECK)
    sparse = [
        m["opened"] for m in rows_of(results, "monthly_trend") if m["month"] > DENSE_PERIOD_END
    ]
    if outside is not None:
        inside = kpi["incidents"] - outside
        text = (
            f"The extract is dense only from March to May 2016: {fmt_int(inside)} of the "
            f"{fmt_int(kpi['incidents'])} incidents ({fmt_pct(share(inside, kpi['incidents']))}) "
            "were opened then."
        )
        if sparse:
            text += f" No later month has more than {fmt_int(max(sparse))} incidents."
        text += " Nothing here describes the second half of 2016."
        notes.append(text)

    text = (
        f"Resolution time is heavily skewed: median {fmt_hours(kpi['median_resolve_hours'])}, "
        f"mean {fmt_hours(kpi['mean_resolve_hours'])}, 90th percentile "
        f"{fmt_hours(kpi['p90_resolve_hours'])}. The median is used throughout."
    )
    unresolved = quality_check(results, NO_RESOLUTION_CHECK)
    if unresolved is not None:
        text += (
            f" {fmt_int(unresolved)} incidents have no resolution time and are left out of "
            "the resolution figures, including the share resolved within 24 hours."
        )
    notes.append(text)
    notes.append(
        "First-touch resolution is a proxy: incidents that were never reassigned and never "
        "reopened."
    )
    return notes


# --------------------------------------------------------------------- formatting


def fmt_int(value: float) -> str:
    return f"{value:,.0f}"


def fmt_pct(value: float) -> str:
    return f"{value:.1f}%"


def fmt_num(value: float | None) -> str:
    """One decimal with thousands separators; a dash for a missing value."""
    return "-" if value is None else f"{value:,.1f}"


def fmt_hours(value: float) -> str:
    return f"{value:,.1f} h"


def fmt_days(hours: float) -> str:
    return f"{hours / 24:.1f} days"


def fmt_date(iso: str, year: bool = True) -> str:
    """'2016-03-06' -> '6 Mar 2016'."""
    day = date.fromisoformat(iso)
    text = f"{day.day} {MONTHS[day.month - 1]}"
    return f"{text} {day.year}" if year else text


def short_label(label: str) -> str:
    """'1 - Critical' -> 'Critical'; other labels are returned unchanged."""
    return label.split(" - ", 1)[1] if " - " in label else label


def _c(value: float) -> str:
    """A coordinate for SVG: at most two decimals, no trailing zeros."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _nice_axis(peak: float) -> tuple[float, float]:
    """(step, top) for an axis from 0 that covers `peak` in at most five round steps."""
    if peak <= 0:
        return 1.0, 1.0
    magnitude = 10 ** math.floor(math.log10(peak))
    for scale in (0.1, 1, 10):
        for multiple in (1, 2, 2.5, 5):
            step = multiple * magnitude * scale
            intervals = math.ceil(peak / step)
            if intervals <= 5:
                return step, step * intervals
    return peak, peak


# ---------------------------------------------------------------- SVG primitives


def _text(x: float, y: float, content: str, cls: str = "", anchor: str = "start") -> str:
    attrs = f' class="{cls}"' if cls else ""
    if anchor != "start":
        attrs += f' text-anchor="{anchor}"'
    return f'<text x="{_c(x)}" y="{_c(y)}"{attrs}>{escape(content)}</text>'


def _line(x1: float, y1: float, x2: float, y2: float, cls: str) -> str:
    return f'<line x1="{_c(x1)}" y1="{_c(y1)}" x2="{_c(x2)}" y2="{_c(y2)}" class="{cls}"/>'


def _rect(x: float, y: float, width: float, height: float, cls: str, extra: str = "") -> str:
    return (
        f'<rect x="{_c(x)}" y="{_c(y)}" width="{_c(max(width, 0))}" '
        f'height="{_c(max(height, 0))}" class="{cls}"{extra}/>'
    )


def _svg(chart_id: str, width: int, height: int, title: str, body: list[str]) -> str:
    return (
        f'<svg class="chart" role="img" aria-labelledby="{chart_id}-title" '
        f'viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        'preserveAspectRatio="xMinYMin meet">'
        f'<title id="{chart_id}-title">{escape(title)}</title>' + "".join(body) + "</svg>"
    )


# ------------------------------------------------------------------------ charts


def priority_chart(rows: list[dict], months: dict[str, dict]) -> str:
    """Two bars per priority (resolved within 4 hours and within 24 hours) plus text columns.

    months maps a priority to its period_check row (March and May within-24-hour shares).
    """
    width, top, row_height = 760, 30, 42
    x0, plot_width = 112, 290
    columns = [(540, "Incidents"), (606, "Median"), (684, "24 h, March"), (758, "24 h, May")]
    plot_height = row_height * len(rows)
    bottom = top + plot_height
    parts = [_text(0, 14, "Priority", "c-head")]
    parts.extend(_text(x, 14, label, "c-head", "end") for x, label in columns)
    for tick in (0, 25, 50, 75, 100):
        x = x0 + plot_width * tick / 100
        parts.append(_line(x, top, x, bottom, "c-grid"))
        parts.append(_text(x, bottom + 15, f"{tick}%", "c-tick", "middle"))
    for index, row in enumerate(rows):
        y = top + index * row_height
        parts.append(_text(0, y + 27, row["priority"], "c-label"))
        for offset, key, cls, words in (
            (6, "resolved_within_4h_pct", "c-accent", "within 4 h"),
            (22, "resolved_within_24h_pct", "c-accent c-soft", "within 24 h"),
        ):
            bar = plot_width * row[key] / 100
            parts.append(_rect(x0, y + offset, bar, 14, cls))
            parts.append(
                f'<text x="{_c(x0 + bar + 7)}" y="{_c(y + offset + 11)}" class="c-value">'
                f'{fmt_pct(row[key])}<tspan class="c-note" dx="6">{words}</tspan></text>'
            )
        month = months.get(row["priority"])
        texts = [
            fmt_int(row["incidents"]),
            fmt_hours(row["median_resolve_hours"]),
            fmt_pct(month["march_within_24h_pct"]) if month else "-",
            fmt_pct(month["may_within_24h_pct"]) if month else "-",
        ]
        for (x, _), text in zip(columns, texts, strict=True):
            parts.append(_text(x, y + 27, text, "c-value", "end"))
    parts.append(_line(x0, top, x0, bottom, "c-axis"))
    parts.append(_text(x0, bottom + 33, "Share of incidents at that priority (%)", "c-title"))
    slowest = min(rows, key=lambda r: r["resolved_within_4h_pct"])
    title = (
        "Share of incidents resolved within 4 hours and within 24 hours at each priority. "
        f"Lowest within 4 hours: {slowest['priority']} at "
        f"{fmt_pct(slowest['resolved_within_4h_pct'])}."
    )
    return _svg("priority", width, bottom + 42, title, parts)


def flag_chart(days: list[dict], run: list[dict], peak: dict, gap: list[dict]) -> str:
    """Daily share resolved within 24 hours against the SLA flag, over closures per day."""
    width, left, right = 760, 50, 14
    top, height1, between, height2 = 30, 144, 36, 72
    bottom1 = top + height1
    top2 = bottom1 + between
    bottom2 = top2 + height2
    plot_width = width - left - right
    slot = plot_width / len(days)
    index_of = {d["day"]: i for i, d in enumerate(days)}

    def x_of(day: dict) -> float:
        return left + slot * (index_of[day["day"]] + 0.5)

    def y_of(pct: float) -> float:
        return bottom1 - height1 * pct / 100

    parts = [_text(0, 14, "Share of incidents opened that day", "c-head")]
    key_x = width - 318
    parts.append(_line(key_x, 10, key_x + 16, 10, "c-line-accent"))
    parts.append(_text(key_x + 21, 14, "Resolved within 24 hours", "c-tick c-strong"))
    parts.append(_line(key_x + 192, 10, key_x + 208, 10, "c-line-warn"))
    parts.append(_text(key_x + 213, 14, "SLA flag met", "c-tick c-strong"))

    band_left, band_right = x_of(run[0]) - slot / 2, x_of(run[-1]) + slot / 2
    parts.append(_rect(band_left, top, band_right - band_left, height1, "c-track"))
    for tick in (0, 25, 50, 75, 100):
        parts.append(_line(left, y_of(tick), left + plot_width, y_of(tick), "c-grid"))
        parts.append(_text(left - 6, y_of(tick) + 4, f"{tick}%", "c-tick", "end"))
    if len(run) > 1:
        parts.append(
            _text(
                (band_left + band_right) / 2,
                top + 13,
                span(run[0]["day"], run[-1]["day"]),
                "c-tick c-strong",
                "middle",
            )
        )
        parts.append(
            _text(
                band_right + 9,
                y_of(13),
                f"flag met on at most {fmt_pct(max(d['sla_met_pct'] for d in run))}",
                "c-small c-halo c-flag-low",
            )
        )

    busy = [d for d in days if d["opened"] >= BUSY_DAY_MIN]
    for key, colour in (("sla_met_pct", "warn"), ("resolved_within_24h_pct", "accent")):
        path = " ".join(f"{_c(x_of(d))},{_c(y_of(d[key]))}" for d in busy if d[key] is not None)
        parts.append(f'<polyline points="{path}" class="c-line-{colour}"/>')
        for day in days:
            if day[key] is None:
                continue
            x, y = _c(x_of(day)), _c(y_of(day[key]))
            if day["opened"] >= BUSY_DAY_MIN:
                parts.append(f'<circle cx="{x}" cy="{y}" r="2" class="c-dot-{colour}"/>')
            else:
                parts.append(f'<circle cx="{x}" cy="{y}" r="1.6" class="c-quiet-{colour}"/>')

    parts.append(_text(0, top2 - 12, "Incidents closed that day", "c-head"))
    step, top_value = _nice_axis(peak["closed"])
    for index in range(round(top_value / step) + 1):
        value = step * index
        y = bottom2 - height2 * value / top_value
        parts.append(_line(left, y, left + plot_width, y, "c-grid"))
        parts.append(_text(left - 6, y + 4, fmt_int(value), "c-tick", "end"))
    for day in days:
        bar = height2 * day["closed"] / top_value
        cls = "c-ink" if day is peak else "c-second"
        parts.append(_rect(x_of(day) - slot * 0.36, bottom2 - bar, slot * 0.72, bar, cls))
        if day["day"][8:] in ("01", "15"):
            parts.append(_line(x_of(day), bottom2, x_of(day), bottom2 + 4, "c-axis"))
            parts.append(
                _text(x_of(day), bottom2 + 16, fmt_date(day["day"], False), "c-tick", "middle")
            )
    parts.append(_line(left, bottom2, left + plot_width, bottom2, "c-axis"))
    peak_top = bottom2 - height2 * peak["closed"] / top_value
    parts.append(
        f'<text x="{_c(x_of(peak) + slot / 2 + 5)}" y="{_c(peak_top + 10)}" class="c-value">'
        f'<tspan class="c-peak">{fmt_int(peak["closed"])}</tspan>'
        f'<tspan class="c-note" dx="5">closed on {fmt_date(peak["day"], False)}</tspan></text>'
    )
    if gap:
        gap_left, gap_right = x_of(gap[0]) - slot / 2, x_of(gap[-1]) + slot / 2
        y = bottom2 - height2 * 0.3
        parts.append(_line(gap_left, y, gap_right, y, "c-axis"))
        parts.append(_line(gap_left, y - 4, gap_left, y + 4, "c-axis"))
        parts.append(_line(gap_right, y - 4, gap_right, y + 4, "c-axis"))
        parts.append(
            _text(
                gap_right - 2,
                y - 7,
                f"{span(gap[0]['day'], gap[-1]['day'])}: "
                f"{fmt_int(sum(d['closed'] for d in gap))} closed",
                "c-small c-halo c-gap",
                "end",
            )
        )
    years = sorted({d["day"][:4] for d in days})
    parts.append(
        _text(
            left + plot_width / 2, bottom2 + 34, f"Day, {' and '.join(years)}", "c-title", "middle"
        )
    )
    title = (
        "Daily share of incidents resolved within 24 hours and share with the SLA flag met, "
        "by opening day, above the number of incidents closed each day. "
        f"{fmt_int(peak['closed'])} incidents were closed on {fmt_date(peak['day'])}."
    )
    return _svg("flag", width, bottom2 + 42, title, parts)


def resolution_chart(weeks: list[dict]) -> str:
    """Share resolved within 24 hours by opening week, with the median written underneath."""
    width, left, right, top, height = 760, 50, 14, 30, 114
    bottom = top + height
    plot_width = width - left - right
    slot = plot_width / len(weeks)
    bar_width = slot * 0.58
    parts = [
        _text(
            0,
            14,
            "Resolved within 24 hours (% of incidents opened in the week ending that Sunday)",
            "c-head",
        )
    ]
    for tick in (0, 25, 50, 75, 100):
        y = bottom - height * tick / 100
        parts.append(_line(left, y, left + plot_width, y, "c-grid"))
        parts.append(_text(left - 6, y + 4, f"{tick}%", "c-tick", "end"))
    for index, week in enumerate(weeks):
        centre = left + slot * (index + 0.5)
        bar = height * week["resolved_within_24h_pct"] / 100
        parts.append(_rect(centre - bar_width / 2, bottom - bar, bar_width, bar, "c-accent"))
        parts.append(
            _text(
                centre,
                bottom - bar - 5,
                fmt_pct(week["resolved_within_24h_pct"]),
                "c-small",
                "middle",
            )
        )
        parts.append(
            _text(centre, bottom + 15, fmt_date(week["week_end"], False), "c-tick", "middle")
        )
        parts.append(
            _text(
                centre,
                bottom + 52,
                fmt_num(week["median_resolve_hours"]),
                "c-value c-median",
                "middle",
            )
        )
    parts.append(_line(left, bottom, left + plot_width, bottom, "c-axis"))
    parts.append(_text(0, bottom + 36, "Median resolve time (hours), same weeks", "c-head"))
    first, last = weeks[0], weeks[-1]
    title = (
        "Share of incidents resolved within 24 hours by opening week: "
        f"{fmt_pct(first['resolved_within_24h_pct'])} in the week ending "
        f"{fmt_date(first['week_end'])} and {fmt_pct(last['resolved_within_24h_pct'])} in the "
        f"week ending {fmt_date(last['week_end'])}."
    )
    return _svg("resolution", width, bottom + 60, title, parts)


def pareto_chart(rows: list[dict], total_categories: int) -> str:
    """Bars of incidents per category with the cumulative share as a line (right axis)."""
    width, height = 620, 240
    left, right, top, base = 50, 46, 32, 52
    plot_width, plot_height = width - left - right, height - top - base
    bottom = top + plot_height
    step, peak = _nice_axis(max(r["incidents"] for r in rows))
    slot = plot_width / len(rows)
    bar_width = slot * 0.62

    parts = [
        _text(0, 14, "Incidents (bars)", "c-head"),
        _text(width, 14, "Cumulative share of all incidents (line)", "c-head", "end"),
    ]
    for index in range(round(peak / step) + 1):
        value = step * index
        y = bottom - plot_height * value / peak
        parts.append(_line(left, y, left + plot_width, y, "c-grid"))
        parts.append(_text(left - 6, y + 4, fmt_int(value), "c-tick", "end"))
    for tick in (0, 25, 50, 75, 100):
        y = bottom - plot_height * tick / 100
        parts.append(_line(left + plot_width, y, left + plot_width + 4, y, "c-axis"))
        parts.append(_text(left + plot_width + 7, y + 4, f"{tick}%", "c-tick"))

    points = []
    for index, row in enumerate(rows):
        centre = left + slot * (index + 0.5)
        bar = plot_height * row["incidents"] / peak
        parts.append(_rect(centre - bar_width / 2, bottom - bar, bar_width, bar, "c-accent"))
        parts.append(
            _text(centre, bottom - bar - 5, fmt_int(row["incidents"]), "c-small", "middle")
        )
        head, _, tail = row["category"].rpartition(" ")
        if head:
            parts.append(_text(centre, bottom + 15, head, "c-tiny", "middle"))
            parts.append(_text(centre, bottom + 28, tail, "c-tick c-strong", "middle"))
        else:
            parts.append(_text(centre, bottom + 15, tail, "c-tick", "middle"))
        points.append((centre, bottom - plot_height * row["cumulative_pct"] / 100))

    mark = bottom - plot_height * 0.8
    parts.append(_line(left, mark, left + plot_width, mark, "c-ref"))
    parts.append(_text(left + plot_width / 2, mark - 5, "80% of incidents", "c-tick", "middle"))
    parts.append(_line(left, bottom, left + plot_width, bottom, "c-axis"))
    path = " ".join(f"{_c(x)},{_c(y)}" for x, y in points)
    parts.append(f'<polyline points="{path}" class="c-line"/>')
    parts.extend(f'<circle cx="{_c(x)}" cy="{_c(y)}" r="3" class="c-dot"/>' for x, y in points)
    last_x, last_y = points[-1]
    parts.append(
        _text(last_x + 6, last_y - 9, fmt_pct(rows[-1]["cumulative_pct"]), "c-value", "end")
    )
    parts.append(
        _text(left + plot_width / 2, height - 4, "Category, largest first", "c-title", "middle")
    )
    title = (
        f"Pareto chart of the {len(rows)} largest of {total_categories} categories. Together "
        f"they hold {fmt_pct(rows[-1]['cumulative_pct'])} of incidents."
    )
    return _svg("pareto", width, height, title, parts)


def weekly_chart(weeks: list[dict]) -> str:
    """Two panels on one time axis: opened and resolved per week, then the open backlog."""
    width, left, right = 760, 50, 14
    top1, height1, gap, height2 = 34, 92, 54, 66
    top2 = top1 + height1 + gap
    bottom1, bottom2 = top1 + height1, top2 + height2
    plot_width = width - left - right
    slot = plot_width / len(weeks)
    bar_width = min(slot * 0.34, 18)

    parts = [_text(0, 14, "Incidents per week", "c-head")]
    key_x = width - 176
    parts.append(_rect(key_x, 5, 10, 10, "c-accent"))
    parts.append(_text(key_x + 15, 14, "Opened", "c-tick"))
    parts.append(_rect(key_x + 84, 5, 10, 10, "c-second"))
    parts.append(_text(key_x + 99, 14, "Resolved", "c-tick"))

    step, peak = _nice_axis(max(max(w["opened"], w["resolved"]) for w in weeks))
    for index in range(round(peak / step) + 1):
        value = step * index
        y = bottom1 - height1 * value / peak
        parts.append(_line(left, y, left + plot_width, y, "c-grid"))
        parts.append(_text(left - 6, y + 4, fmt_int(value), "c-tick", "end"))
    for index, week in enumerate(weeks):
        centre = left + slot * (index + 0.5)
        opened = height1 * week["opened"] / peak
        resolved = height1 * week["resolved"] / peak
        parts.append(_rect(centre - bar_width - 1, bottom1 - opened, bar_width, opened, "c-accent"))
        parts.append(_rect(centre + 1, bottom1 - resolved, bar_width, resolved, "c-second"))
    parts.append(_line(left, bottom1, left + plot_width, bottom1, "c-axis"))

    parts.append(_text(0, top2 - 30, "Open incidents at the end of the week", "c-head"))
    step, peak = _nice_axis(max(w["open_at_week_end"] for w in weeks))
    for index in range(round(peak / step) + 1):
        value = step * index
        y = bottom2 - height2 * value / peak
        parts.append(_line(left, y, left + plot_width, y, "c-grid"))
        parts.append(_text(left - 6, y + 4, fmt_int(value), "c-tick", "end"))
    points = []
    for index, week in enumerate(weeks):
        centre = left + slot * (index + 0.5)
        y = bottom2 - height2 * week["open_at_week_end"] / peak
        points.append((centre, y))
        parts.append(
            _text(centre, bottom2 + 15, fmt_date(week["week_end"], False), "c-tick", "middle")
        )
    parts.append(_line(left, bottom2, left + plot_width, bottom2, "c-axis"))
    path = " ".join(f"{_c(x)},{_c(y)}" for x, y in points)
    parts.append(f'<polyline points="{path}" class="c-line"/>')
    for (x, y), week in zip(points, weeks, strict=True):
        parts.append(f'<circle cx="{_c(x)}" cy="{_c(y)}" r="3" class="c-dot"/>')
        parts.append(_text(x, y - 8, fmt_int(week["open_at_week_end"]), "c-small c-halo", "middle"))
    years = sorted({w["week_end"][:4] for w in weeks})
    parts.append(
        _text(
            left + plot_width / 2,
            bottom2 + 34,
            f"Week ending (Sunday), {' and '.join(years)}",
            "c-title",
            "middle",
        )
    )
    busiest = max(weeks, key=lambda w: w["open_at_week_end"])
    title = (
        "Weekly incidents opened and resolved, and the open backlog at each week end. "
        f"The backlog peaks at {fmt_int(busiest['open_at_week_end'])} in the week ending "
        f"{fmt_date(busiest['week_end'])}."
    )
    return _svg("weekly", width, bottom2 + 42, title, parts)


def arrival_grid(rows: list[dict]) -> list[list[int]]:
    """Incident counts as a 7 x 24 grid: grid[weekday - 1][hour], zero where there is no row."""
    grid = [[0] * 24 for _ in WEEKDAYS]
    for row in rows:
        grid[row["weekday"] - 1][row["hour"]] = row["incidents"]
    return grid


def heatmap_chart(grid: list[list[int]]) -> str:
    """7 x 24 grid of arrivals with every count printed, row totals and hourly totals."""
    width, left, total_width, top = 760, 78, 52, 24
    cell_width, cell_height = (width - left - total_width) / 24, 20
    grid_bottom = top + cell_height * 7
    margin_top, margin_height = grid_bottom + 18, 26
    peak = max(max(day) for day in grid) or 1
    by_hour = [sum(day[hour] for day in grid) for hour in range(24)]
    hour_peak = max(by_hour) or 1

    parts = [_text(width - 2, top - 8, "Total", "c-head", "end")]
    for hour in range(24):
        centre = left + cell_width * (hour + 0.5)
        parts.append(_text(centre, top - 8, f"{hour:02d}", "c-tick", "middle"))
        bar = margin_height * by_hour[hour] / hour_peak
        parts.append(
            _rect(
                left + cell_width * hour,
                margin_top + margin_height - bar,
                cell_width - 1,
                bar,
                "c-second",
            )
        )
        if by_hour[hour] == hour_peak:
            parts.append(
                _text(
                    centre,
                    margin_top + margin_height - bar - 4,
                    fmt_int(hour_peak),
                    "c-small",
                    "middle",
                )
            )
    for day, counts in enumerate(grid):
        y = top + cell_height * day
        parts.append(_text(0, y + 14, WEEKDAYS[day], "c-label"))
        for hour, count in enumerate(counts):
            x = left + cell_width * hour
            opacity = 0.04 + 0.5 * count / peak
            parts.append(
                _rect(
                    x,
                    y,
                    cell_width - 1,
                    cell_height - 1,
                    "c-accent",
                    f' fill-opacity="{opacity:.3f}"',
                )
            )
            parts.append(_text(x + (cell_width - 1) / 2, y + 14, str(count), "c-cell", "middle"))
        parts.append(_text(width - 2, y + 14, fmt_int(sum(counts)), "c-value", "end"))
    baseline = margin_top + margin_height
    parts.append(_text(0, baseline - 2, "All days", "c-label"))
    parts.append(_line(left, baseline, left + cell_width * 24 - 1, baseline, "c-axis"))
    parts.append(_text(width - 2, baseline - 2, fmt_int(sum(by_hour)), "c-value", "end"))
    parts.append(
        _text(
            left + cell_width * 12,
            baseline + 18,
            "Hour of day the incident was opened (00 to 23)",
            "c-title",
            "middle",
        )
    )
    day, hour = max(
        ((d, h) for d in range(7) for h in range(24)), key=lambda cell: grid[cell[0]][cell[1]]
    )
    title = (
        "Heatmap of incidents opened by weekday and hour. The busiest hour is "
        f"{WEEKDAYS[day]} {hour:02d}:00 with {fmt_int(grid[day][hour])} incidents."
    )
    return _svg("arrivals", width, baseline + 26, title, parts)


# ------------------------------------------------------------------- HTML pieces


def _bar_cell(value: float, text: str, scale: float = 100.0, warn: bool = False) -> str:
    """A table cell holding a number and a bar whose length is value / scale."""
    fraction = max(0.0, min(1.0, value / scale)) if scale else 0.0
    cls = "bar warn" if warn else "bar"
    return (
        f'<td class="{cls}"><span class="bv">{escape(text)}</span>'
        f'<span class="bt"><span class="bf" style="width:{fraction * 100:.1f}%"></span></span></td>'
    )


def _cell(text: str, numeric: bool = False, wrap: bool = False) -> str:
    if numeric:
        return f'<td class="num">{escape(text)}</td>'
    return f'<td class="wrap">{escape(text)}</td>' if wrap else f"<td>{escape(text)}</td>"


def _table(headers: list[tuple[str, bool]], body_rows: list[list[str]], caption: str) -> str:
    """headers: (label, numeric). body_rows: lists of ready-made <td> strings."""
    head = "".join(
        f'<th scope="col" class="{"num" if numeric else "txt"}">{escape(label)}</th>'
        for label, numeric in headers
    )
    body = "".join(f"<tr>{''.join(cells)}</tr>" for cells in body_rows)
    return (
        f'<table><caption class="sr">{escape(caption)}</caption>'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    )


def _notes(items: list[str]) -> str:
    return (
        '<aside class="notes">' + "".join(f"<p>{escape(item)}</p>" for item in items) + "</aside>"
    )


def _section(title: str, lead: str, body: str) -> str:
    return f'<section><h2>{escape(title)}</h2><p class="lead">{escape(lead)}</p>{body}</section>'


def _join_and(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


# ---------------------------------------------------------------------- sections


def _header(results: dict[str, dict]) -> str:
    kpi = rows_of(results, "kpi_summary")[0]
    subtitle = (
        f"{fmt_int(kpi['incidents'])} incidents opened {fmt_date(kpi['first_opened'])} "
        f"to {fmt_date(kpi['last_opened'])}"
    )
    outside = quality_check(results, OUTSIDE_DENSE_CHECK)
    if outside is not None:
        inside = kpi["incidents"] - outside
        subtitle += (
            f"; {fmt_int(inside)} of them ({fmt_pct(share(inside, kpi['incidents']))}) "
            "between March and May 2016"
        )
    figures = [
        ("Incidents", fmt_int(kpi["incidents"]), "one row per incident"),
        (
            "Median time to resolve",
            fmt_hours(kpi["median_resolve_hours"]),
            f"mean {fmt_hours(kpi['mean_resolve_hours'])}",
        ),
        (
            "90th percentile",
            fmt_hours(kpi["p90_resolve_hours"]),
            fmt_days(kpi["p90_resolve_hours"]),
        ),
        (
            "Resolved within 24 hours",
            fmt_pct(kpi["resolved_within_24h_pct"]),
            "of those with a resolution time",
        ),
        (
            "Reassigned at least once",
            fmt_pct(kpi["reassigned_pct"]),
            f"twice or more {fmt_pct(kpi['bounced_pct'])}",
        ),
        ("Reopened", fmt_pct(kpi["reopened_pct"]), "after being resolved"),
        ("First-touch", fmt_pct(kpi["first_touch_pct"]), "never reassigned or reopened"),
    ]
    items = "".join(
        f"<div><dt>{escape(label)}</dt><dd>{escape(value)}</dd>"
        f'<dd class="sub">{escape(note)}</dd></div>'
        for label, value, note in figures
    )
    return (
        "<header><h1>IT incident analysis</h1>"
        f'<p class="subtitle">{escape(subtitle)}</p>'
        f'<p class="source">{escape(SOURCE_LINE)}</p></header>'
        f'<dl class="figures" aria-label="Headline figures">{items}</dl>'
    )


def _flag_section(results: dict[str, dict]) -> str:
    days = rows_of(results, "daily_service_level")
    kpi = rows_of(results, "kpi_summary")[0]
    checks = rows_of(results, "sla_flag_check")
    _, _, run = flag_step(days)
    peak, gap = closure_gap(days)
    speeds = [d["resolved_within_24h_pct"] for d in run if d["opened"] >= BUSY_DAY_MIN]
    lead = (
        f"For incidents opened from {span(run[0]['day'], run[-1]['day'])} 2016 the SLA flag was "
        f"met on at most {fmt_pct(max(d['sla_met_pct'] for d in run))} a day, while the share "
        f"actually resolved within 24 hours stayed between {fmt_pct(min(speeds))} and "
        f"{fmt_pct(max(speeds))} on working days."
    )
    if gap:
        lead += (
            f" Over the {len(gap)} days from {span(gap[0]['day'], gap[-1]['day'])} only "
            f"{fmt_int(sum(d['closed'] for d in gap))} incidents were closed, and then "
            f"{fmt_int(peak['closed'])} were closed on {fmt_date(peak['day'], False)}."
        )
    notes = [
        "The flag is decided when an incident is closed, and closure is normally an automatic "
        "step some days after the fix. When closures stopped, quickly resolved incidents sat "
        "unclosed past their deadline and were flagged as missed through no fault of whoever "
        "fixed them.",
        f'Anyone reading "{fmt_pct(kpi["sla_met_pct"])} met SLA" off this system would be '
        "describing a closure job, not the service desk. The rest of this page measures time "
        "from opening to resolution and ignores the flag.",
        f"Days with fewer than {BUSY_DAY_MIN} incidents opened, mostly weekends, are faint "
        "points left off the lines. Why closures stopped is not in the data.",
    ]
    body = [
        [
            _cell(r["check_name"], wrap=True),
            _cell(fmt_int(r["matching"]), True),
            _cell(fmt_int(r["incidents"]), True),
            _bar_cell(
                share(r["matching"], r["incidents"]), fmt_pct(share(r["matching"], r["incidents"]))
            ),
            _cell(r["note"], wrap=True),
        ]
        for r in checks
    ]
    table = _table(
        [
            ("Check on the flag", False),
            ("Matching", True),
            ("Of", True),
            ("Share", False),
            ("What it is a share of, and what it shows", False),
        ],
        body,
        "Evidence about what the SLA flag responds to",
    )
    chart = flag_chart(days, run, peak, gap)
    return _section(
        "The SLA flag measures closure, not resolution",
        lead,
        f'<div class="split"><figure>{chart}</figure>{_notes(notes)}</div>'
        f'<div class="below">{table}</div>',
    )


def _resolution_section(results: dict[str, dict]) -> str:
    weeks = rows_of(results, "weekly_resolution")
    first, last = weeks[0], weeks[-1]
    lead = (
        f"The median resolve time fell from {fmt_hours(first['median_resolve_hours'])} for "
        f"incidents opened in the week ending {fmt_date(first['week_end'], False)} to "
        f"{fmt_hours(last['median_resolve_hours'])} in the week ending "
        f"{fmt_date(last['week_end'])}"
    )
    overall = period_check(results, "Overall")
    if overall:
        row = next(iter(overall.values()))
        lead += (
            f"; {fmt_pct(row['march_within_24h_pct'])} of incidents opened in March were resolved "
            f"within 24 hours, against {fmt_pct(row['may_within_24h_pct'])} in May"
        )
    lead += "."
    notes = [
        "A comparison across the whole extract could simply reflect this change over time, so "
        "the comparisons below are repeated within March alone and within May alone.",
    ]
    low_numbers = quality_check(results, LOW_NUMBER_CHECK)
    if low_numbers:
        notes.append(
            f"{fmt_int(low_numbers)} incidents have a number below INC0000100, so numbering "
            "starts near zero on the first day. The log appears to begin when this system went "
            "live, and the first weeks look like a team and a tool settling in. That reading "
            "is an inference."
        )
    return _section(
        "Resolution got faster over three months",
        lead,
        f'<div class="split"><figure>{resolution_chart(weeks)}</figure>{_notes(notes)}</div>',
    )


def _priority_section(results: dict[str, dict]) -> str:
    rows = rows_of(results, "sla_by_priority")
    months = period_check(results, "Priority")
    first = rows[0]
    busiest = max(rows, key=lambda r: r["incidents"])
    lead = (
        f"{fmt_pct(first['resolved_within_4h_pct'])} of {short_label(first['priority'])} "
        f"incidents are resolved within 4 hours, against "
        f"{fmt_pct(busiest['resolved_within_4h_pct'])} of {short_label(busiest['priority'])} "
        f"ones, and the median is {fmt_hours(first['median_resolve_hours'])} against "
        f"{fmt_hours(busiest['median_resolve_hours'])}."
    )
    if first["priority"] in months and busiest["priority"] in months:
        high, usual = months[first["priority"]], months[busiest["priority"]]
        lead += (
            " The pattern holds in both months: within 24 hours it is "
            f"{fmt_pct(high['march_within_24h_pct'])} against "
            f"{fmt_pct(usual['march_within_24h_pct'])} in March and "
            f"{fmt_pct(high['may_within_24h_pct'])} against "
            f"{fmt_pct(usual['may_within_24h_pct'])} in May."
        )
    notes = [
        f"There are only {fmt_int(first['incidents'])} {short_label(first['priority'])} "
        f"incidents ({fmt_pct(first['share_pct'])} of the total), and "
        f"{fmt_int(months[first['priority']]['march_incidents'])} in March and "
        f"{fmt_int(months[first['priority']]['may_incidents'])} in May, so their figures move "
        "more than the others."
        if first["priority"] in months
        else f"There are only {fmt_int(first['incidents'])} {short_label(first['priority'])} "
        "incidents, so their figures move more than the others.",
        "Urgent incidents are probably harder, so some gap is expected. A gap this size, in "
        "the wrong direction on the 4-hour measure, suggests they are not handled on a faster "
        "path. This is an association, not a cause.",
    ]
    chart = priority_chart(rows, months)
    return _section(
        "Higher priority means slower",
        lead,
        f'<div class="split"><figure>{chart}</figure>{_notes(notes)}</div>',
    )


def _handover_section(results: dict[str, dict]) -> str:
    rows = rows_of(results, "reassignment_cost")
    months = period_check(results, "Times reassigned")
    first, last = rows[0], rows[-1]
    lead = (
        f"Incidents that were never reassigned ({fmt_pct(first['share_pct'])} of the total) took "
        f"a median {fmt_hours(first['median_resolve_hours'])} and "
        f"{fmt_pct(first['resolved_within_24h_pct'])} were resolved within 24 hours; of those "
        f"reassigned {last['reassignments']} times, {fmt_pct(last['resolved_within_24h_pct'])} "
        f"were, with a median of {fmt_hours(last['median_resolve_hours'])}. Each extra handover "
        "goes with a lower share in both March and May."
    )
    longest = max(r["median_resolve_hours"] for r in rows)

    def month(row: dict, key: str) -> str:
        found = months.get(str(row["reassignments"]))
        return fmt_pct(found[key]) if found else "-"

    reassigned = _table(
        [
            ("Times reassigned", False),
            ("Share", True),
            ("Median resolve (h)", False),
            ("Within 24 h", False),
            ("In March", True),
            ("In May", True),
        ],
        [
            [
                _cell(str(r["reassignments"])),
                _cell(fmt_pct(r["share_pct"]), True),
                _bar_cell(r["median_resolve_hours"], fmt_num(r["median_resolve_hours"]), longest),
                _bar_cell(r["resolved_within_24h_pct"], fmt_pct(r["resolved_within_24h_pct"])),
                _cell(month(r, "march_within_24h_pct"), True),
                _cell(month(r, "may_within_24h_pct"), True),
            ]
            for r in rows
        ],
        "Resolution time by number of reassignments",
    )
    caution = (
        "This is an association, not proof of cause: harder incidents are also the ones that "
        "get passed between groups."
    )

    groups = sorted(
        rows_of(results, "first_assignment"), key=lambda r: r["incidents"], reverse=True
    )
    groups = groups[:FIRST_GROUP_TOP]
    passer = max(groups, key=lambda r: r["reassigned_pct"])
    routing = (
        f"{groups[0]['first_group']} was the first group assigned on "
        f"{fmt_int(groups[0]['incidents'])} incidents and {fmt_pct(groups[0]['reassigned_pct'])} "
        f"of those were later reassigned. {passer['first_group']} passed on "
        f"{fmt_pct(passer['reassigned_pct'])} of the {fmt_int(passer['incidents'])} it received "
        "first, which is the profile of a dispatch queue."
    )
    first_groups = _table(
        [
            ("First group assigned", False),
            ("Incidents", True),
            ("Share", True),
            ("Later reassigned", False),
            ("Closed by same group", True),
        ],
        [
            [
                _cell(r["first_group"]),
                _cell(fmt_int(r["incidents"]), True),
                _cell(fmt_pct(r["share_pct"]), True),
                _bar_cell(r["reassigned_pct"], fmt_pct(r["reassigned_pct"])),
                _cell(fmt_pct(r["closed_by_same_group_pct"]), True),
            ]
            for r in groups
        ],
        "Routing at intake by first group assigned",
    )

    paths = rows_of(results, "handling_paths")
    incidents = sum(r["incidents"] for r in paths)
    slow = sum(r["slow_incidents"] for r in paths)
    straight = [
        r
        for r in paths
        if r["handling"] == "Not reassigned" and r["waiting"] == "No wait on caller"
    ]
    path_note = '"Slow" means more than 24 hours to resolve.'
    if len(straight) == 1:
        direct = straight[0]
        path_note += (
            f" The straight-through path resolves {fmt_pct(direct['resolved_within_24h_pct'])} "
            "within a day. The other three paths are "
            f"{fmt_pct(share(incidents - direct['incidents'], incidents))} of incidents and "
            f"{fmt_pct(share(slow - direct['slow_incidents'], slow))} of the slow ones."
        )
    path_table = _table(
        [
            ("Handling", False),
            ("Waiting", False),
            ("Share of incidents", True),
            ("Within 24 h", True),
            ("Share of slow incidents", False),
        ],
        [
            [
                _cell(r["handling"]),
                _cell(r["waiting"]),
                _cell(fmt_pct(share(r["incidents"], incidents)), True),
                _cell(fmt_pct(r["resolved_within_24h_pct"]), True),
                _bar_cell(
                    share(r["slow_incidents"], slow),
                    fmt_pct(share(r["slow_incidents"], slow)),
                    warn=True,
                ),
            ]
            for r in paths
        ],
        "Slow incidents by handling path",
    )

    waiting = {r["path"]: r for r in rows_of(results, "waiting_on_user")}
    waited, direct = waiting.get("Waited on caller"), waiting.get("Never waited on caller")
    wait_note = ""
    if waited and direct:
        wait_note = (
            f"The {fmt_pct(waited['share_pct'])} of incidents that were ever put on hold for the "
            f"caller have a median of {fmt_hours(waited['median_resolve_hours'])} against "
            f"{fmt_hours(direct['median_resolve_hours'])} for the rest, and "
            f"{fmt_pct(waited['resolved_within_24h_pct'])} of them are resolved within 24 hours "
            f"against {fmt_pct(direct['resolved_within_24h_pct'])}."
        )
        check = period_check(results, "Waited on caller")
        if "Yes" in check and "No" in check:
            wait_note += (
                f" In March it is {fmt_pct(check['Yes']['march_within_24h_pct'])} against "
                f"{fmt_pct(check['No']['march_within_24h_pct'])}, in May "
                f"{fmt_pct(check['Yes']['may_within_24h_pct'])} against "
                f"{fmt_pct(check['No']['may_within_24h_pct'])}."
            )

    left = (
        f"<div><h3>By times reassigned</h3>{reassigned}"
        f'<p class="note">{escape(caution)}</p>'
        f'<h3 class="gap">Routing at intake: the {len(groups)} largest first groups</h3>'
        f'{first_groups}<p class="note">{escape(routing)}</p></div>'
    )
    right = (
        f"<div><h3>By handling path</h3>{path_table}"
        f'<p class="note">{escape(path_note)}</p>'
        f'<h3 class="gap">Waiting on the caller</h3>'
        f'<p class="note wait">{escape(wait_note)}</p></div>'
    )
    return _section(
        "Handovers and waiting on the caller", lead, f'<div class="pair">{left}{right}</div>'
    )


def _pareto_section(results: dict[str, dict]) -> str:
    every = rows_of(results, "category_pareto")
    rows = every[:PARETO_TOP]
    half = next((r for r in rows if r["cumulative_pct"] >= 50), None)
    lead = (
        f"The {len(rows)} largest of {len(every)} categories hold "
        f"{fmt_pct(rows[-1]['cumulative_pct'])} of incidents"
    )
    if half:
        lead += (
            f"; the first {half['rank']} alone hold {fmt_pct(half['cumulative_pct'])}. "
            "Volume and delay are different lists: compare the share resolved within 24 hours "
            "and the number that took longer"
        )
    lead += "."
    body = [
        [
            _cell(r["category"]),
            _cell(fmt_int(r["incidents"]), True),
            _cell(fmt_pct(r["share_pct"]), True),
            _cell(fmt_pct(r["cumulative_pct"]), True),
            _cell(fmt_pct(r["resolved_within_24h_pct"]), True),
            _cell(fmt_int(r["over_24h"]), True),
            _cell(fmt_num(r["median_resolve_hours"]), True),
        ]
        for r in rows
    ]
    table = _table(
        [
            ("Category", False),
            ("Incidents", True),
            ("Share", True),
            ("Cumulative", True),
            ("Within 24 h", True),
            ("Over 24 h", True),
            ("Median (h)", True),
        ],
        body,
        f"The {len(rows)} largest categories",
    )
    chart = pareto_chart(rows, len(every))
    return _section(
        "Top categories (Pareto)",
        lead,
        f'<div class="pair wide-left"><figure>{chart}</figure><div>{table}</div></div>',
    )


def _linked(row: dict) -> str:
    return f"{fmt_int(row['problem_linked'])} ({fmt_pct(row['problem_linked_pct'])})"


def _repeat_section(results: dict[str, dict]) -> str:
    specific, unspecific = repeat_issues(results)
    kpi = rows_of(results, "kpi_summary")[0]
    lead = (
        f"Across all incidents, {fmt_pct(kpi['problem_linked_pct'])} are linked to a problem "
        "record. Grouping by category and symptom (pairs logged at least 50 times) shows two "
        "different kinds of repetition."
    )

    blocks = []
    caption = "No repeat issue has a specific symptom recorded."
    table = ""
    if specific:
        top = specific[0]
        caption = (
            "Quick, specific and never investigated. Where a real symptom is recorded, the most "
            f"frequent issues are fast fixes: {top['category']}, {top['symptom']} was logged "
            f"{fmt_int(top['incidents'])} times with a median of "
            f"{fmt_hours(top['median_resolve_hours'])} and {fmt_int(top['problem_linked'])} "
            "problem records, the profile of a request that could be automated."
        )
        table = _table(
            [
                ("Category", False),
                ("Symptom", False),
                ("Incidents", True),
                ("Problem-linked", True),
                ("Median (h)", True),
                ("Within 24 h", True),
            ],
            [
                [
                    _cell(r["category"]),
                    _cell(r["symptom"]),
                    _cell(fmt_int(r["incidents"]), True),
                    _cell(_linked(r), True),
                    _cell(fmt_num(r["median_resolve_hours"]), True),
                    _cell(fmt_pct(r["resolved_within_24h_pct"]), True),
                ]
                for r in specific
            ],
            "Repeat issues with a specific symptom, by incident count",
        )
    blocks.append(
        "<div><h3>Specific symptoms, by incident count</h3>"
        f'<p class="note">{escape(caption)}</p>{table}</div>'
    )

    caption = "Every repeat issue has a specific symptom recorded."
    table = ""
    if unspecific:
        top = unspecific[0]
        caption = (
            "Slow, and impossible to analyse. Ranked by total hours open, the costliest groups "
            "have either no symptom recorded or the same catch-all code, so the data cannot "
            f"say whether each is one fault or many: {top['category']} has "
            f"{fmt_int(top['incidents'])} incidents with a median of "
            f"{fmt_hours(top['median_resolve_hours'])} ({fmt_days(top['median_resolve_hours'])})."
        )
        table = _table(
            [
                ("Category", False),
                ("Symptom label", False),
                ("Incidents", True),
                ("Problem-linked", True),
                ("Median (h)", True),
                ("Total hours", True),
            ],
            [
                [
                    _cell(r["category"]),
                    f'<td class="muted">{escape(r["symptom"])}</td>',
                    _cell(fmt_int(r["incidents"]), True),
                    _cell(_linked(r), True),
                    _cell(fmt_num(r["median_resolve_hours"]), True),
                    _cell(fmt_int(r["total_resolve_hours"]), True),
                ]
                for r in unspecific
            ],
            "Repeat issues with no usable symptom, by total hours open",
        )
    blocks.append(
        "<div><h3>No usable symptom, by total hours open</h3>"
        f'<p class="note">{escape(caption)}</p>{table}</div>'
    )
    return _section("Repeat issues", lead, f'<div class="pair">{"".join(blocks)}</div>')


def _backlog_section(results: dict[str, dict]) -> str:
    weeks = charted_weeks(results)
    peak, last = max(weeks, key=lambda w: w["open_at_week_end"]), weeks[-1]
    opened, resolved = sum(w["opened"] for w in weeks), sum(w["resolved"] for w in weeks)
    lead = (
        f"The open backlog peaked at {fmt_int(peak['open_at_week_end'])} incidents in the week "
        f"ending {fmt_date(peak['week_end'])} and stood at {fmt_int(last['open_at_week_end'])} "
        f"on {fmt_date(last['week_end'])}; over these {len(weeks)} weeks {fmt_int(opened)} "
        f"incidents were opened and {fmt_int(resolved)} resolved."
    )
    notes = [
        f"Weeks after {fmt_date(LAST_CHARTED_WEEK)} are left out. The extract holds almost no "
        "incidents opened after May 2016, so later weeks would show only the old backlog "
        "draining, not a change in workload.",
        "The log starts empty, so part of the early rise is simply the queue filling up.",
        "An incident is open at a week end if it was opened by then and not yet resolved. "
        "Where the log has no resolution time, the closing time is used.",
    ]
    return _section(
        "Workload and backlog",
        lead,
        f'<div class="split"><figure>{weekly_chart(weeks)}</figure>{_notes(notes)}</div>',
    )


def _arrival_section(results: dict[str, dict]) -> str:
    grid = arrival_grid(rows_of(results, "arrival_heatmap"))
    total = sum(sum(day) for day in grid)
    day, hour = max(
        ((d, h) for d in range(7) for h in range(24)), key=lambda cell: grid[cell[0]][cell[1]]
    )
    office = sum(sum(counts[8:18]) for counts in grid[:5])
    weekend = sum(sum(counts) for counts in grid[5:])
    lead = (
        f"The busiest hour of the week is {WEEKDAYS[day]} {hour:02d}:00 with "
        f"{fmt_int(grid[day][hour])} incidents; {fmt_pct(share(office, total))} of all incidents "
        "are opened on weekdays between 08:00 and 18:00."
    )
    notes = [
        f"Weekends account for {fmt_pct(share(weekend, total))} of incidents. Each cell is the "
        "count for that weekday and hour over the whole extract; darker means more.",
        "Times are as recorded; the log does not state a time zone.",
    ]
    return _section(
        "When incidents arrive",
        lead,
        f'<div class="split"><figure>{heatmap_chart(grid)}</figure>{_notes(notes)}</div>',
    )


def _group_section(results: dict[str, dict]) -> str:
    rows = sorted(rows_of(results, "group_performance"), key=lambda r: r["incidents"], reverse=True)
    total = rows_of(results, "kpi_summary")[0]["incidents"]
    top = rows[0]
    slowest = max(rows, key=lambda r: r["median_resolve_hours"])
    lead = (
        f"{top['assignment_group']} held {fmt_int(top['incidents'])} incidents at closure "
        f"({fmt_pct(share(top['incidents'], total))} of all) with a median of "
        f"{fmt_hours(top['median_resolve_hours'])}. Across the {len(rows)} groups with 200 or "
        f"more incidents the slowest is {slowest['assignment_group']}: a median of "
        f"{fmt_hours(slowest['median_resolve_hours'])} over {fmt_int(slowest['incidents'])} "
        "incidents."
    )
    body = [
        [
            _cell(r["assignment_group"]),
            _cell(fmt_int(r["incidents"]), True),
            _cell(fmt_num(r["median_resolve_hours"]), True),
            _bar_cell(r["resolved_within_24h_pct"], fmt_pct(r["resolved_within_24h_pct"])),
            _cell(f"{r['avg_reassignments']:.2f}", True),
            _cell(fmt_pct(r["reopened_pct"]), True),
        ]
        for r in rows
    ]
    table = _table(
        [
            ("Group", False),
            ("Incidents", True),
            ("Median (h)", True),
            ("Within 24 h", False),
            ("Avg. reassignments", True),
            ("Reopened", True),
        ],
        body,
        "Resolver groups with 200 or more incidents",
    )
    note = (
        "A group is the one holding the incident at the end. Groups handle different kinds of "
        "work, so a low share can reflect a harder queue rather than a slower team."
    )
    return _section("Resolver groups", lead, table + f'<p class="note">{escape(note)}</p>')


def _quality_section(results: dict[str, dict]) -> str:
    rows = rows_of(results, "data_quality")
    body = [
        [_cell(r["check_name"]), _cell(fmt_int(r["affected"]), True), _cell(r["note"], wrap=True)]
        for r in rows
    ]
    table = _table(
        [("Check", False), ("Count", True), ("What it means", False)],
        body,
        "Data-quality checks",
    )
    return _section(
        "Data quality and limits",
        "These checks and limits bound how far the figures above can be trusted.",
        table,
    )


def _limits(results: dict[str, dict]) -> str:
    items = "".join(f"<li>{escape(item)}</li>" for item in caveats(results))
    return f'<ul class="limits" aria-label="Limits of the data">{items}</ul>'


# -------------------------------------------------------------------------- page

CSS = """
:root {
  color-scheme: light dark;
  --bg: #ffffff; --ink: #1b2026; --muted: #59636e; --rule: #cfd5db; --grid: #e6e9ec;
  --track: #eceff2; --accent: #2f5f96; --second: #a3adb8; --warn: #b9502a;
}
@media screen and (prefers-color-scheme: dark) {
  :root {
    --bg: #14171a; --ink: #e4e7ea; --muted: #9ba5af; --rule: #3a424a; --grid: #272d33;
    --track: #262c32; --accent: #7ba6d8; --second: #6f7a86; --warn: #e58a63;
  }
}
* { box-sizing: border-box; }
html { background: var(--bg); }
body {
  margin: 0; color: var(--ink); background: var(--bg);
  font: 13.5px/1.5 system-ui, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  font-variant-numeric: tabular-nums;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
.page { max-width: 1180px; padding: 28px 28px 40px; }
h1 { margin: 0; font-size: 22px; line-height: 1.25; font-weight: 650; letter-spacing: -0.01em; }
h2 { margin: 0 0 4px; font-size: 15px; line-height: 1.3; font-weight: 650; }
h3 { margin: 0; font-size: 13px; line-height: 1.3; font-weight: 650; }
p { margin: 0; }
.subtitle { margin-top: 4px; font-size: 14px; }
.source { margin-top: 2px; font-size: 12px; color: var(--muted); }
.figures {
  display: grid; grid-template-columns: repeat(7, auto); justify-content: space-between;
  gap: 0 20px; margin: 18px 0 0; padding: 10px 0;
  border-top: 1px solid var(--ink); border-bottom: 1px solid var(--rule);
}
.figures dt { font-size: 12px; color: var(--muted); }
.figures dd { margin: 0; font-size: 18px; line-height: 1.35; font-weight: 600; }
.figures dd.sub { font-size: 12px; font-weight: 400; color: var(--muted); }
section { margin-top: 26px; padding-top: 12px; border-top: 1px solid var(--rule); }
.lead { max-width: 92ch; margin-bottom: 12px; }
.split { display: grid; grid-template-columns: minmax(0, 760px) minmax(0, 1fr); gap: 32px; }
.pair { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 0 40px; }
.pair.wide-left { grid-template-columns: minmax(0, 600px) minmax(0, 1fr); gap: 0 28px; }
.pair > section { min-width: 0; }
.below { margin-top: 14px; }
h3.gap { margin-top: 18px; }
h3 + table, h3 + .note.wait { margin-top: 6px; }
h3 + .note { margin: 2px 0 8px; }
td.muted { color: var(--muted); }
figure { margin: 0; }
.chart { display: block; width: 100%; height: auto; max-width: 100%; overflow: visible; }
.notes p, .note { font-size: 12px; line-height: 1.5; color: var(--muted); }
.notes p + p { margin-top: 8px; }
.note { margin-top: 8px; max-width: 92ch; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: 4px 14px 4px 0; text-align: left; vertical-align: baseline; }
th:last-child, td:last-child { padding-right: 0; }
th {
  font-size: 12px; font-weight: 600; color: var(--muted); line-height: 1.3;
  vertical-align: bottom; border-bottom: 1px solid var(--ink);
}
td { border-bottom: 1px solid var(--grid); white-space: nowrap; }
td.wrap { white-space: normal; }
.num { text-align: right; }
td.num, .bv {
  font-family: ui-monospace, "Cascadia Mono", Consolas, "SF Mono", Menlo, monospace;
  font-size: 12.5px; white-space: nowrap;
}
td.bar { white-space: nowrap; }
.bv { display: inline-block; min-width: 6ch; text-align: right; }
.bt {
  display: inline-block; width: 56px; height: 9px; margin-left: 8px;
  background: var(--track); vertical-align: baseline;
}
.bf { display: block; height: 100%; background: var(--accent); }
.warn .bf { background: var(--warn); }
.limits { margin: 18px 0 0; padding-left: 18px; font-size: 12.5px; max-width: 110ch; }
.limits li + li { margin-top: 4px; }
footer {
  margin-top: 28px; padding-top: 10px; border-top: 1px solid var(--rule);
  font-size: 12px; color: var(--muted);
}
code { font-family: ui-monospace, "Cascadia Mono", Consolas, Menlo, monospace; font-size: 12px; }
.sr {
  position: absolute; width: 1px; height: 1px; overflow: hidden;
  clip-path: inset(50%); white-space: nowrap;
}
.chart text { font-size: 11.5px; fill: var(--muted); }
.chart .c-head { font-size: 12px; font-weight: 600; }
.chart .c-label { font-size: 12.5px; fill: var(--ink); }
.chart .c-value { font-size: 12.5px; font-weight: 600; fill: var(--ink); }
.chart .c-note { font-weight: 400; fill: var(--muted); }
.chart .c-small { font-size: 11px; fill: var(--ink); }
.chart .c-cell { font-size: 10.5px; fill: var(--ink); }
.chart .c-strong { fill: var(--ink); }
.chart .c-tiny { font-size: 10px; }
.chart .c-title { font-size: 12px; }
.chart .c-halo { paint-order: stroke; stroke: var(--bg); stroke-width: 3px; }
.c-grid { stroke: var(--grid); stroke-width: 1; }
.c-axis { stroke: var(--muted); stroke-width: 1; }
.c-ref { stroke: var(--muted); stroke-width: 1; stroke-dasharray: 4 3; }
.c-track { fill: var(--track); }
.c-accent { fill: var(--accent); }
.c-second { fill: var(--second); }
.c-ink { fill: var(--ink); }
.c-soft { fill-opacity: 0.42; }
.c-line-warn { fill: none; stroke: var(--warn); stroke-width: 1.5; stroke-linejoin: round; }
.c-dot-warn { fill: var(--warn); }
.c-quiet-accent { fill: var(--bg); stroke: var(--accent); stroke-width: 1; stroke-opacity: 0.5; }
.c-quiet-warn { fill: var(--bg); stroke: var(--warn); stroke-width: 1; stroke-opacity: 0.5; }
.c-line-accent { fill: none; stroke: var(--accent); stroke-width: 1.5; stroke-linejoin: round; }
.c-dot-accent { fill: var(--accent); }

.c-line { fill: none; stroke: var(--ink); stroke-width: 1.5; stroke-linejoin: round; }
.c-dot { fill: var(--ink); stroke: var(--bg); stroke-width: 1.5; }
@media screen and (max-width: 980px) {
  .split, .pair, .pair.wide-left { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .figures { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px 20px; }
}
@page { size: letter; margin: 0.35in 0.4in; }
@media print {
  body { font-size: 7.1pt; line-height: 1.26; }
  .page { max-width: none; padding: 0; }
  h1 { font-size: 14pt; }
  h2 { font-size: 9pt; margin-bottom: 1pt; }
  h3 { font-size: 7.6pt; }
  .below { margin-top: 5pt; }
  h3.gap { margin-top: 7pt; }
  h3 + .note { margin: 1pt 0 3pt; }
  .subtitle { font-size: 8.5pt; margin-top: 1pt; }
  .source, .figures dt, .figures dd.sub, .notes p, .note, th, footer { font-size: 6.8pt; }
  .figures { margin-top: 6pt; padding: 4pt 0; gap: 0 10pt; }
  .figures dd { font-size: 10.5pt; }
  section { margin-top: 3pt; padding-top: 2pt; }
  .lead + div { break-before: avoid; }
  figure, tr, .notes, .limits li { break-inside: avoid; }
  h2, h3, .lead { break-after: avoid; }
  .lead { max-width: none; margin-bottom: 4pt; }
  .split { grid-template-columns: minmax(0, 68fr) minmax(0, 32fr); gap: 14pt; }
  .pair { gap: 0 18pt; }
  .pair.tail { grid-template-columns: minmax(0, 45fr) minmax(0, 55fr); }
  .pair.wide-left { grid-template-columns: minmax(0, 54fr) minmax(0, 46fr); gap: 0 14pt; }
  th, td { padding: 0.2pt 6pt 0.2pt 0; }
  td.num, .bv, code { font-size: 6.8pt; }
  .bt { width: 30pt; height: 5pt; margin-left: 4pt; }
  .bv { min-width: 5.5ch; }
  .note { margin-top: 3pt; max-width: none; }
  .notes p + p { margin-top: 4pt; }
  .limits { margin-top: 5pt; max-width: none; padding-left: 10pt; font-size: 6.6pt; }
  .limits { line-height: 1.2; }
  .limits li + li { margin-top: 0; }
  footer { margin-top: 3pt; padding-top: 2pt; }
}
"""


def render_dashboard(results: dict[str, dict]) -> str:
    """The whole page as one HTML string."""
    sections = [
        _header(results),
        _flag_section(results),
        _resolution_section(results),
        _priority_section(results),
        _handover_section(results),
        _pareto_section(results),
        _repeat_section(results),
        _backlog_section(results),
        _arrival_section(results),
        f'<div class="pair tail">{_group_section(results)}{_quality_section(results)}</div>',
        _limits(results),
        "<footer>Generated from the SQL in <code>sql/queries</code> by "
        "<code>incidents build</code>.</footer>",
    ]
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        "<title>IT incident analysis</title>\n"
        f'<style>{CSS}</style>\n</head>\n<body>\n<main class="page">\n'
        + "\n".join(sections)
        + "\n</main>\n</body>\n</html>\n"
    )


def build_dashboard(results: dict[str, dict], path: Path) -> None:
    """Write the dashboard for `results` to `path`. Raises ReportError on an empty result."""
    page = render_dashboard(results)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8", newline="\n")
