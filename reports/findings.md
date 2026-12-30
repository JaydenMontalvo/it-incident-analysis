# Findings: where this service desk loses time

**Data:** 24,918 IT incidents from a ServiceNow audit log (UCI Machine Learning
Repository, CC BY 4.0), opened between 29 February 2016 and 16 February 2017.
**Method:** SQL over SQLite; every figure below comes from a query in
[`sql/queries`](../sql/queries) and its output in [`results`](results).

## Summary

1. **The system's own SLA flag cannot be used to judge speed.** It is set when an
   incident is closed, and closure is an automatic step five days after resolution. When
   closures stopped for two weeks in March and 3,114 incidents were then closed in one
   evening, thousands of quickly resolved incidents were flagged as missed. This report
   measures speed directly: the share of incidents resolved within 24 hours, which is
   51.7% overall.
2. **The service got much faster over three months.** 34.6% of incidents opened in March
   were resolved within 24 hours, against 63.6% in May. The log appears to start when
   this ServiceNow instance went live.
3. **Higher priority means slower, not faster.** 14.4% of Critical incidents are resolved
   within 4 hours, against 41.1% of Moderate ones.
4. **Handovers and waiting on the caller are where the time goes.** Incidents that were
   reassigned or waited on the caller are 56.3% of the volume and 84.3% of everything that
   took longer than a day.
5. **Repeat issues are fixed one ticket at a time.** 1.5% of incidents are linked to a
   problem record, and six in ten have no usable symptom recorded.

The data shows association, not cause. Each section says what was measured, how I checked
it, and what I would do next.

## 1. The SLA flag measures closure, not resolution

The log has a `made_sla` flag on every incident, and 63.4% of incidents have it set to
met. Before using it I checked what it responds to.

| Check | Result |
|---|---:|
| Missed incidents whose flag changed on the closing update | 9,113 of 9,115 |
| Incidents closed 5 days after resolution (within 0.1 of a day) | 20,120 of 23,362 |
| Moderate incidents where the flag equals "open to close took over 9 days" | 22,976 of 23,466 |
| Critical or High, resolved within 4 hours, still flagged missed | 117 of 122 |

So the flag is decided at closure, closure normally happens automatically five days after
the fix, and for Moderate priority the flag is reproduced almost exactly by one rule on
open-to-close time. For Critical and High, an automatic five-day wait makes a short target
impossible to meet however fast the fix was.

Then closure itself broke:

| Day | Incidents closed |
|---|---:|
| 2016-03-09 | 232 |
| 2016-03-10 | 26 |
| 2016-03-15 | 3 |
| 2016-03-23 | 1 |
| 2016-03-24 | 3,114 |

Only 78 incidents were closed in the 14 days from 10 to 23 March, and 3,114 were closed
on 24 March. Incidents opened in early March sat unclosed past their deadline through no
fault of whoever fixed them:

| Resolved within 1 hour | Incidents | Flagged as missed |
|---|---:|---:|
| Opened before 16 March | 517 | 318 (61.5%) |
| Opened 16 March or later | 7,013 | 94 (1.3%) |

**What this means.** Anyone reading "63.4% met SLA" or "Critical incidents miss SLA 98%
of the time" off this system would be describing a closure job, not the service desk.

**Next step.** Report resolution-based measures instead, and ask the ServiceNow
administrator why closures stopped between 10 and 23 March. The rest of this report uses
time from opening to resolution and ignores the flag.

Queries: [`15_sla_flag_check.sql`](../sql/queries/15_sla_flag_check.sql),
[`14_daily_service_level.sql`](../sql/queries/14_daily_service_level.sql).

## 2. The service got much faster over three months

| Week ending | Incidents opened | Median resolve time | Resolved within 24 hours |
|---|---:|---:|---:|
| 2016-03-06 | 1,858 | 91.3 h | 28.6% |
| 2016-03-13 | 2,073 | 99.1 h | 26.9% |
| 2016-04-03 | 2,174 | 28.7 h | 46.8% |
| 2016-04-17 | 1,995 | 4.3 h | 59.7% |
| 2016-05-01 | 2,046 | 1.2 h | 66.8% |
| 2016-05-22 | 1,779 | 2.7 h | 66.1% |

The median fell from about four days to a few hours while weekly volume stayed level.
Incident numbers begin at INC0000045 on the first day of the log, which suggests the
extract starts when this ServiceNow instance went live, and the first weeks look like a
team and a tool settling in.

**Why it matters for everything below.** A comparison across the whole extract could
simply be reflecting this change over time. I therefore repeated each comparison within
March alone and within May alone
([`18_period_check.sql`](../sql/queries/18_period_check.sql)) and give both figures.

**A limit.** The extract is dense only from March to May 2016: 98.1% of incidents were
opened in those 13 weeks, and later months hold fewer than 100 each, so nothing here
describes the second half of 2016.

Query: [`16_weekly_resolution.sql`](../sql/queries/16_weekly_resolution.sql).

## 3. Higher priority means slower

| Priority | Incidents | Resolved within 4 hours | Resolved within 24 hours | Median resolve time |
|---|---:|---:|---:|---:|
| 1 - Critical | 270 | 14.4% | 30.0% | 80.2 h |
| 2 - High | 408 | 20.3% | 41.9% | 38.2 h |
| 3 - Moderate | 23,466 | 41.1% | 52.0% | 21.6 h |
| 4 - Low | 774 | 48.5% | 55.5% | 5.0 h |

Critical incidents take almost four times as long as Moderate ones at the median, which
is the opposite of what priority is for. It holds in both months: within 24 hours,
Critical against Moderate is 20.5% against 34.7% in March and 31.3% against 63.5% in May.

**Read with care.** Critical incidents are probably harder, so some gap is expected. A
gap this size, in the wrong direction on the 4-hour measure, suggests they are not
handled on a faster path. There are only 270 of them.

**Next step.** Sample the Critical incidents that took more than a day and trace where
they waited. Query: [`02_sla_by_priority.sql`](../sql/queries/02_sla_by_priority.sql).

## 4. Handovers and waiting on the caller

| Times reassigned | Share of incidents | Median resolve time | Resolved within 24 hours | In March | In May |
|---|---:|---:|---:|---:|---:|
| 0 | 54.4% | 0.7 h | 73.1% | 59.5% | 79.7% |
| 1 | 25.0% | 42.1 h | 41.5% | 28.3% | 54.5% |
| 2 | 9.2% | 103.0 h | 21.5% | 15.0% | 25.5% |
| 3 or more | 11.4% | 191.8 h | 7.9% | 4.1% | 12.7% |

Each extra handover goes with a large drop in the share resolved within a day, in both
months. Separately, the 22.0% of incidents that were ever put in "Awaiting User Info" have
a median of 175.6 hours against 3.1 hours for the rest, and 11.1% of them are resolved
within 24 hours against 64.1%.

Putting the two together, every incident with a resolution time falls into one of four
paths:

| Path | Share of incidents | Resolved within 24 hours | Share of all slow incidents |
|---|---:|---:|---:|
| Reassigned, no wait on caller | 32.9% | 39.5% | 41.2% |
| Reassigned and waited on caller | 15.7% | 7.2% | 30.1% |
| Not reassigned, no wait | 43.7% | 82.6% | 15.7% |
| Not reassigned, waited on caller | 7.7% | 19.0% | 12.9% |

"Slow" means more than 24 hours to resolve. The straight-through path resolves 82.6%
within a day. The other three paths are 56.3% of incidents and 84.3% of the slow ones.

**Read with care.** Harder incidents are more likely to be reassigned, so reassignment is
partly a symptom of difficulty and not only a cause of delay.

**Next steps.**

- *Routing.* Group 70 was the first group assigned on 12,790 incidents and 41.7% of those
  were later reassigned. Group 20 passed on 91.7% of the 1,367 incidents it received
  first, which is the profile of a dispatch queue. Check whether intake categories could
  route directly to the resolving group.
- *Waiting on callers.* Add automatic reminders and a time limit before closure for
  incidents in "Awaiting User Info".

Queries: [`05_reassignment_cost.sql`](../sql/queries/05_reassignment_cost.sql),
[`10_waiting_on_user.sql`](../sql/queries/10_waiting_on_user.sql),
[`13_handling_paths.sql`](../sql/queries/13_handling_paths.sql),
[`17_first_assignment.sql`](../sql/queries/17_first_assignment.sql).

## 5. A few categories carry most of the work, and one carries the delay

Four of 52 categories account for 48.2% of incidents, and eleven account for 79.2%.

| Category | Incidents | Share | Resolved within 24 hours | Median resolve time |
|---|---:|---:|---:|---:|
| Category 42 | 3,558 | 14.3% | 74.4% | 0.6 h |
| Category 26 | 3,338 | 13.4% | 55.5% | 5.6 h |
| Category 53 | 2,678 | 10.8% | 47.0% | 27.9 h |
| Category 46 | 2,432 | 9.8% | 38.6% | 65.7 h |

Volume and pain are different lists. Category 42 is the largest but is resolved in under
an hour. Category 46 is fourth by volume and has the most incidents that took over a
day: 1,446.

Query: [`04_category_pareto.sql`](../sql/queries/04_category_pareto.sql).

## 6. Repeat issues are fixed one ticket at a time

Across all incidents, 1.5% are linked to a problem record. Grouping by category and
symptom shows two different kinds of repetition.

**Quick, specific, and never investigated.** Where a real symptom is recorded, the most
frequent issues are fast fixes with almost no root-cause records:

| Issue | Incidents | Linked to a problem record | Median resolve time |
|---|---:|---:|---:|
| Category 42, Symptom 534 | 1,597 | 0 (0.0%) | 0.2 h |
| Category 26, Symptom 116 | 398 | 1 (0.3%) | 1.0 h |
| Category 35, Symptom 506 | 354 | 0 (0.0%) | 0.2 h |
| Category 42, Symptom 532 | 344 | 1 (0.3%) | 18.2 h |

One issue was logged 1,597 times and resolved in about twelve minutes each time. That is
the profile of a request that could be automated or moved to self-service.

**Slow, and impossible to analyse.** Ranked by total hours open, the costliest groups
have either no symptom recorded or the same catch-all symptom code, which sits on 37.1%
of incidents:

| Category | Symptom | Incidents | Linked to a problem record | Median resolve time | Total hours open |
|---|---|---:|---:|---:|---:|
| Category 34 | Symptom 491 | 218 | 0 (0.0%) | 910.2 h | 330,738 |
| Category 46 | Symptom 491 | 1,016 | 30 (3.0%) | 28.0 h | 226,066 |
| Category 46 | (not recorded) | 635 | 36 (5.7%) | 53.7 h | 208,971 |
| Category 53 | Symptom 491 | 1,270 | 3 (0.2%) | 18.4 h | 144,478 |

Ranking by hours and not by count surfaces Category 34: only 218 incidents, but a median
of 910 hours (38 days), and none has a problem record. Because the symptom is not coded,
the data cannot say whether these are one fault or many.

**Next steps.** Automate or publish a self-service fix for Category 42, Symptom 534. For
Category 34, sample 20 incidents by hand to find what they share, since the log cannot
tell us. Query: [`09_recurring_issues.sql`](../sql/queries/09_recurring_issues.sql).

## 7. The service desk runs on one team, by phone, in office hours

- **One group does the first-line work.** Group 70 held 9,444 incidents at closure
  (37.9%), with a median of 0.3 hours. Specialist groups are far slower; Group 10 has a
  median of 402.4 hours across 343 incidents.
- **Phone is 99.1% of contacts.** Self-service is 0.6% (158 incidents). Only 14.3% of
  incidents used a knowledge-base article.
- **Demand is concentrated.** 82.7% of incidents arrive on weekdays between 08:00 and
  18:00, peaking on Monday at 09:00 (814 incidents in that hour across the period).
  Weekends are 4.8%. Times are as recorded; the log does not state a time zone.
- **Backlog.** Open incidents peaked at 1,999 in the week ending 20 March 2016, fell to
  1,467 by 10 April, and then held between about 1,260 and 1,400 through May. The log
  starts empty, so part of the early rise is simply the queue filling up.

Queries: [`06_group_performance.sql`](../sql/queries/06_group_performance.sql),
[`12_contact_channel.sql`](../sql/queries/12_contact_channel.sql),
[`08_arrival_heatmap.sql`](../sql/queries/08_arrival_heatmap.sql),
[`07_weekly_backlog.sql`](../sql/queries/07_weekly_backlog.sql).

## 8. Data quality limits what can be concluded

| Check | Incidents affected | Consequence |
|---|---:|---|
| No configuration item recorded | 24,864 (99.8%) | Cannot analyse by affected system |
| Symptom is the catch-all code | 9,256 (37.1%) | Repeat-issue analysis is coarse |
| No symptom recorded | 5,839 (23.4%) | No symptom to group on |
| No assignment group | 2,157 (8.7%) | Left out of group comparison |
| No resolution time | 1,556 (6.2%) | Left out of resolution-time figures |
| Opened outside March to May 2016 | 481 (1.9%) | Months cannot be compared |
| Re-categorised after logging | 1,152 (4.6%) | Intake categories are sometimes wrong |

**Six in ten incidents have no usable symptom**, and almost none name the affected
system. Better coding at intake is the cheapest improvement here, because every
root-cause analysis depends on it.

Query: [`11_data_quality.sql`](../sql/queries/11_data_quality.sql).

## Recommendations, in order of expected return

1. **Stop reporting the SLA flag as it stands.** Measure SLA on time to resolution, and
   fix or monitor the automatic closure job that stalled in March.
2. **Give Critical and High incidents a faster path.** They are currently the slowest.
3. **Cut handovers at intake.** Route by category to the resolving group; review Group
   20's 91.7% pass-on rate.
4. **Chase callers automatically** when an incident is waiting on them.
5. **Automate the fast repeat requests,** starting with Category 42, Symptom 534, and
   investigate the long-running Category 34 incidents by hand.
6. **Make symptom and configuration item mandatory at logging,** and retire the catch-all
   symptom.

## What this analysis cannot say

- Whether reassignment or waiting *causes* the delay. The data shows they go together.
- What the SLA targets are. The 9-day rule for Moderate priority is inferred from the
  data, not documented.
- Why closures stopped in March, or why resolution sped up. The go-live reading fits the
  incident numbering but is an inference.
- What the categories mean. Labels were anonymised by the publisher.
- Anything about customer satisfaction or cost per ticket, which need data this log does
  not contain.
