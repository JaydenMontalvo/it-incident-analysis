# IT incident analysis

A SQL analysis of 24,918 real IT incidents from a ServiceNow service desk: what the
standard KPIs say, why one of them cannot be trusted, and where the time is really lost.

![Top of the dashboard: headline figures and the chart showing the SLA flag collapsing while resolution speed holds steady](docs/dashboard.png)

**Read the findings:** [reports/findings.md](reports/findings.md) ·
**Dashboard:** [reports/dashboard.html](reports/dashboard.html) (download and open) ·
**Workbook:** [reports/incident_kpis.xlsx](reports/incident_kpis.xlsx) ·
**SQL:** [sql/queries](sql/queries)

## What I found

1. **The system's SLA flag measures a closure job, not the service desk.** It is set when
   an incident is closed, and closure is automatic five days after resolution. Closures
   stopped for two weeks in March and 3,114 incidents were then closed in one evening, so
   61.5% of incidents that had been fixed within an hour were flagged as missed. I
   replaced the flag with a direct measure: the share resolved within 24 hours.
2. **Resolution got much faster over three months**, from 34.6% within 24 hours in March
   to 63.6% in May. The log appears to start at the go-live of the ticketing system.
3. **Higher priority means slower.** 14.4% of Critical incidents are resolved within
   4 hours, against 41.1% of Moderate ones.
4. **Handovers and waiting on the caller are where the time goes.** Those incidents are
   56.3% of the volume and 84.3% of everything that took longer than a day.
5. **Repeat issues are fixed one ticket at a time.** One issue was logged 1,597 times and
   never linked to a problem record. Six in ten incidents have no usable symptom recorded.

Each of these comes with the evidence, the caveats and a recommended next step in the
[findings report](reports/findings.md).

## The part worth reading first

My first draft of this analysis reported that Critical and High incidents "miss SLA 99% of
the time" and treated a dip in March as a change in how the flag was configured. Both
were wrong. A review pass asked what the flag actually responds to, and the event log
answered: 9,113 of 9,115 misses flip on the closing update, not at resolution. The
query that shows it is [`15_sla_flag_check.sql`](sql/queries/15_sla_flag_check.sql).

The lesson I took is to check what a field measures before building on it, and the repo
now has a step for that. The commit history keeps the wrong version and the correction.

## The data

The [Incident management process enriched event log](https://archive.ics.uci.edu/dataset/498/incident+management+process+enriched+event+log)
from the UCI Machine Learning Repository (CC BY 4.0): an audit log exported from a real
ServiceNow instance, 141,712 update events covering 24,918 incidents. The publishers
anonymised people, groups, categories and symptoms (for example `Category 42`), and there
is no free text. Details and citation: [data/DATA_SOURCE.md](data/DATA_SOURCE.md).

The extract is dense only from March to May 2016 (98.1% of incidents), so this is a
three-month picture.

## How it works

```
data/raw/incident_event_log.zip      the published file, unmodified
        │  load.py: '?' to NULL, day-first timestamps to ISO text
        ▼
incident_events  (SQLite)            one row per update
        │  sql/02_incidents.sql: first and last event per incident
        ▼
incidents                            one row per incident
        │  sql/queries/*.sql: 18 queries
        ▼
reports/results/*.csv                one result per query
        │
        ├─ reports/dashboard.html    static page, inline SVG charts, no JavaScript
        ├─ reports/incident_kpis.xlsx
        └─ reports/findings.md       the written analysis
```

### The SQL

| Query | Question |
|---|---|
| [`01_kpi_summary`](sql/queries/01_kpi_summary.sql) | Headline figures: median, 90th percentile, share within 24 hours |
| [`02_sla_by_priority`](sql/queries/02_sla_by_priority.sql) | Are urgent incidents resolved faster? |
| [`04_category_pareto`](sql/queries/04_category_pareto.sql) | Which few categories make up most of the work? |
| [`05_reassignment_cost`](sql/queries/05_reassignment_cost.sql) | How does resolution time change with each handover? |
| [`07_weekly_backlog`](sql/queries/07_weekly_backlog.sql) | How many incidents were open at the end of each week? |
| [`09_recurring_issues`](sql/queries/09_recurring_issues.sql) | Which issues repeat, and are they linked to a problem record? |
| [`13_handling_paths`](sql/queries/13_handling_paths.sql) | Where do the slow incidents come from? |
| [`15_sla_flag_check`](sql/queries/15_sla_flag_check.sql) | What does the SLA flag actually measure? |
| [`16_weekly_resolution`](sql/queries/16_weekly_resolution.sql) | Did the service get faster? |
| [`18_period_check`](sql/queries/18_period_check.sql) | Do the findings hold within March alone and May alone? |

The rest cover monthly volume, arrivals by hour, resolver groups, contact channel, routing
at intake, waiting on the caller, the daily view and data-quality checks.

Techniques used, all in plain SQLite:

- **Window functions** to collapse an event log to the first and last event per incident,
  and to compute medians and 90th percentiles, which SQLite has no built-in function for.
- **`LAG`** over each incident's history to find the update on which a flag changed.
- **A recursive CTE** to generate a calendar of weeks, so weeks with no activity still
  appear in the backlog.
- **Running totals** for the Pareto cumulative percentage.
- **`FILTER` and conditional aggregates** to put two periods side by side in one pass.

## How I checked the work

- **Hand-computed fixtures.** Each query is run against a few invented incidents where the
  right answer can be worked out on paper
  ([tests/test_queries.py](tests/test_queries.py)).
- **Cross-checks on the real data.** Every breakdown must add up to all 24,918 incidents,
  the backlog must equal arrivals minus resolutions week by week and end at zero, and the
  Pareto must end at 100%.
- **The report is tested against the data.** Every figure quoted in
  [findings.md](reports/findings.md) is recomputed from the query results
  ([tests/test_findings.py](tests/test_findings.py)). This caught two wrong claims while I
  was writing.
- **Reproducible in CI.** The workflow rebuilds everything from the raw zip and fails if
  the committed results differ from what the SQL produces.
- **Robustness.** Because resolution speed changed so much over the period, each
  comparison is repeated within March and within May.

## Run it

Requires Python 3.10 or newer. Nothing else to install: SQLite ships with Python.

```bash
git clone https://github.com/JaydenMontalvo/it-incident-analysis
cd it-incident-analysis
pip install -e ".[dev]"

incidents build     # zip -> database -> results -> dashboard and workbook
pytest
```

`incidents build` takes about fifteen seconds. To explore the data yourself, open
`data/incidents.db` in any SQLite client and query the `incidents` table.

## Limits

- **Association, not cause.** Reassigned incidents take longer, but harder incidents are
  also more likely to be reassigned.
- **No SLA definitions.** The targets are not in the data. The 9-day rule for Moderate
  priority is inferred from how the flag behaves.
- **Anonymised labels.** I can say Category 46 is slow, not what Category 46 is.
- **Three months of dense data** from one organisation in 2016.
- **No cost or satisfaction data**, so nothing here is in money or in customer terms.

## Layout

```
data/            the raw zip and its source and licence
sql/             schema, the incidents table, and one file per query
src/incident_analysis/
  load.py        zip to SQLite, with cleaning rules
  analysis.py    runs the queries and exports results
  dashboard.py   builds the HTML dashboard
  workbook.py    builds the Excel workbook
  cli.py         the `incidents` command
reports/         findings, dashboard, workbook and query results
tests/           fixtures, query tests, report tests, findings consistency tests
```

## Licence

Code and written analysis: MIT. Data: CC BY 4.0, see [data/DATA_SOURCE.md](data/DATA_SOURCE.md).
