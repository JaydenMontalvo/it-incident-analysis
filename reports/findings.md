# Findings: where this service desk loses time

**Data:** 24,918 IT incidents from a ServiceNow audit log (UCI Machine Learning
Repository, CC BY 4.0), opened between 29 February 2016 and 16 February 2017.
**Method:** SQL over SQLite; every figure below comes from a query in
[`sql/queries`](../sql/queries) and its output in [`results`](results).

## Summary

Most incidents are handled quickly: the median is resolved in 22.1 hours, and the 54% that
are never reassigned have a median of 0.7 hours. Four things stand out.

1. **The headline SLA figure is not one steady rate.** Overall 63.4% of incidents met SLA,
   but attainment was about 4% a day for ten days in March and jumped overnight. From
   28 March onward it was 76.3%. I treat the March weeks as an anomaly to be explained
   and re-check every other finding without them.
2. **High-priority incidents almost never meet their SLA**, in either period. 7 of 678
   Critical and High incidents did.
3. **Reassigned incidents and incidents waiting on the caller account for 80% of all SLA
   misses** while making up 53% of the volume.
4. **Root-cause work is rare.** Only 1.5% are linked to a problem record, and six in ten
   incidents have no usable symptom recorded to analyse.

The data cannot show cause, only association, and the SLA targets themselves are not in
the extract. Each finding below says what was measured and what I would check next.

## 1. The SLA figure hides a step change in March

SLA attainment by the day an incident was opened:

| Opened | Incidents | Met SLA |
|---|---:|---:|
| 2016-03-14 | 459 | 3.9% |
| 2016-03-15 | 382 | 5.2% |
| 2016-03-16 | 372 | 54.0% |
| 2016-03-17 | 334 | 55.4% |

From 6 to 15 March the daily rate never rose above 5.2%, then it moved to 54.0% from one
day to the next. Service desks do not improve tenfold overnight. A change in how the SLA
flag was configured or recorded is the likelier explanation, though a major outage that
ended on 15 March would look similar.

Splitting the extract at 28 March, once the rate had settled:

| Period | Incidents | Missed SLA |
|---|---:|---:|
| Early: opened before 28 March | 7,592 | 65.6% |
| Stable: opened 28 March to 31 May | 17,052 | 23.7% |

The early period is 30.5% of incidents but 54.6% of all missed SLAs. Anyone quoting the
overall 63.4% is mostly describing four unusual weeks.

**Next step.** Ask the ServiceNow administrator what changed on 16 March 2016. Until
that is known, 76.3% (the stable period) is the better estimate of normal service.

**How the rest of this report handles it.** Counts and resolution times use all
incidents. Every SLA comparison below was repeated on the stable period alone, and the
stable figures are shown next to the overall ones. None of the conclusions changes.

Queries: [`14_daily_service_level.sql`](../sql/queries/14_daily_service_level.sql),
[`15_stable_period_check.sql`](../sql/queries/15_stable_period_check.sql).

## 2. Service level falls as priority rises

| Priority | Incidents | Met SLA | Median resolve time |
|---|---:|---:|---:|
| 1 - Critical | 270 | 5 (1.9%) | 80.2 h |
| 2 - High | 408 | 2 (0.5%) | 38.2 h |
| 3 - Moderate | 23,466 | 15,145 (64.5%) | 21.6 h |
| 4 - Low | 774 | 651 (84.1%) | 5.0 h |

Critical incidents take almost four times as long as Moderate ones at the median, which
is the opposite of what priority is for. This is not the March anomaly: in the stable
period Critical and High still miss 98.4% and 99.3% of the time, while Moderate misses
22.1% and Low 3.6%.

**Read with care.** High-priority targets are tighter, so some gap is expected, and 368
incidents were re-prioritised after logging. Neither explains 99% missing. A flag that is
almost always "missed" for two priorities may also mean their SLA definitions are
misconfigured.

**Next step.** Pull the SLA definitions for priorities 1 and 2. Either the targets are
unachievable as written, or these incidents are not being routed and staffed differently
from routine ones. Query: [`02_sla_by_priority.sql`](../sql/queries/02_sla_by_priority.sql).

## 3. Reassignment and waiting on the caller

| Times reassigned | Share of incidents | Median resolve time | Missed SLA | Missed SLA, stable period |
|---|---:|---:|---:|---:|
| 0 | 54.4% | 0.7 h | 21.6% | 12.2% |
| 1 | 25.0% | 42.1 h | 42.9% | 28.6% |
| 2 | 9.2% | 103.0 h | 60.1% | 49.3% |
| 3 or more | 11.4% | 191.8 h | 75.0% | 63.5% |

Each extra handover goes with a large jump in resolution time and in missed SLAs, and the
pattern is just as clear in the stable period. Separately, the 22.0% of incidents that
were ever put in "Awaiting User Info" have a median of 175.6 hours against 3.1 hours for
the rest, and 70.7% of them miss SLA (58.8% against 16.2% in the stable period).

Putting the two together, every incident falls into one of four paths:

| Path | Share of incidents | Missed SLA | Share of all misses |
|---|---:|---:|---:|
| Reassigned, no wait on caller | 30.9% | 44.6% | 37.6% |
| Reassigned and waited on caller | 14.7% | 75.1% | 30.2% |
| Not reassigned, no wait | 47.1% | 15.4% | 19.9% |
| Not reassigned, waited on caller | 7.2% | 61.8% | 12.2% |

The straight-through path (47.1% of incidents) misses SLA 15.4% of the time. The other
three paths produce 80.1% of all misses.

**Read with care.** Harder incidents are more likely to be reassigned, so reassignment is
partly a symptom of difficulty and not only a cause of delay.

**Next steps.**

- *Routing.* 12,791 incidents were first assigned to Group 70, and 41.7% of those were
  later reassigned. One group, Group 20, passed on 91.7% of the 1,367 incidents it
  received first. Check whether Group 20 is a dispatch queue, and whether intake
  categories could route directly to the resolving group.
- *Waiting on callers.* Check whether the SLA clock pauses in "Awaiting User Info". If it
  does not, these misses are partly a measurement artefact. If it does, add automatic
  reminders and a time limit before auto-closure.

Queries: [`05_reassignment_cost.sql`](../sql/queries/05_reassignment_cost.sql),
[`10_waiting_on_user.sql`](../sql/queries/10_waiting_on_user.sql),
[`13_sla_miss_breakdown.sql`](../sql/queries/13_sla_miss_breakdown.sql).

## 4. A few categories carry most of the work, and one carries the delay

Four of 52 categories account for 48.2% of incidents, and eleven account for 79.2%.

| Category | Incidents | Share | Missed SLA | Median resolve time |
|---|---:|---:|---:|---:|
| Category 42 | 3,558 | 14.3% | 19.4% | 0.6 h |
| Category 26 | 3,338 | 13.4% | 30.5% | 5.6 h |
| Category 53 | 2,678 | 10.8% | 37.7% | 27.9 h |
| Category 46 | 2,432 | 9.8% | 51.6% | 65.7 h |

Volume and pain are different lists. Category 42 is the largest but is resolved in under
an hour. Category 46 is fourth by volume and misses SLA more than half the time: its
1,254 misses are 13.8% of every missed SLA in the data.

Query: [`04_category_pareto.sql`](../sql/queries/04_category_pareto.sql).

## 5. Repeat issues are fixed one ticket at a time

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

**Slow, and impossible to analyse.** Ranked by total hours open, the costliest groups all
carry the same catch-all symptom code, which appears on 37.1% of incidents across dozens
of categories:

| Category (symptom not specified) | Incidents | Linked to a problem record | Median resolve time | Total hours open |
|---|---:|---:|---:|---:|
| Category 34 | 218 | 0 (0.0%) | 910.2 h | 330,738 |
| Category 46 | 1,016 | 30 (3.0%) | 28.0 h | 226,066 |
| Category 53 | 1,270 | 3 (0.2%) | 18.4 h | 144,478 |
| Category 42 | 718 | 17 (2.4%) | 6.4 h | 121,681 |

Ranking by hours and not by count surfaces Category 34: only 218 incidents, but a median
of 910 hours (38 days), and none has a problem record. Because the symptom is not coded,
the data cannot say whether these are one fault or many.

**Next steps.** Automate or publish a self-service fix for Category 42, Symptom 534. For
Category 34, sample 20 incidents by hand to find what they share, since the log cannot
tell us. Query: [`09_recurring_issues.sql`](../sql/queries/09_recurring_issues.sql).

## 6. The service desk runs on one team, by phone, in office hours

- **One group does the first-line work.** Group 70 resolved 9,444 incidents (37.9%) with a
  median of 0.3 hours. Specialist groups are far slower; Group 10 has a median of 402.4
  hours across 343 incidents and misses SLA on 74.9%.
- **Phone is 99.1% of contacts.** Self-service is 0.6% (158 incidents). Only 14.3% of
  incidents used a knowledge-base article.
- **Demand is concentrated.** 82.7% of incidents arrive on weekdays between 08:00 and
  18:00, peaking on Monday at 09:00 (814 incidents in that hour across the period).
  Weekends are 4.8%.
- **Backlog.** Open incidents peaked at 1,999 in the week ending 20 March 2016, fell to
  1,467 by 10 April, and then held between about 1,260 and 1,400 through May, with
  arrivals and resolutions roughly in balance each week.

Queries: [`06_group_performance.sql`](../sql/queries/06_group_performance.sql),
[`12_contact_channel.sql`](../sql/queries/12_contact_channel.sql),
[`08_arrival_heatmap.sql`](../sql/queries/08_arrival_heatmap.sql),
[`07_weekly_backlog.sql`](../sql/queries/07_weekly_backlog.sql).

## 7. Data quality limits what can be concluded

| Check | Incidents affected | Consequence |
|---|---:|---|
| No configuration item recorded | 24,864 (99.8%) | Cannot analyse by affected system |
| Symptom is the catch-all code | 9,256 (37.1%) | Recurring-issue analysis is coarse |
| No symptom recorded | 5,839 (23.4%) | Left out of recurring-issue analysis |
| No assignment group | 2,157 (8.7%) | Left out of group comparison |
| No resolution time | 1,556 (6.2%) | Left out of resolution-time figures |
| Opened outside March to May 2016 | 481 (1.9%) | Months cannot be compared |
| Re-categorised after logging | 1,153 (4.6%) | Intake categories are sometimes wrong |

Two of these matter most.

- **Six in ten incidents have no usable symptom**, and almost none name the affected
  system. Better coding at intake is the cheapest improvement here, because every
  root-cause analysis depends on it.
- **The extract is not a full year.** 98.1% of incidents were opened in the 13 weeks from
  March to May 2016, and later months hold fewer than 100 each. I report totals and
  weekly figures within that window and do not compare months.

Query: [`11_data_quality.sql`](../sql/queries/11_data_quality.sql).

## Recommendations, in order of expected return

1. **Find out what changed on 16 March 2016** before using any SLA figure for a decision.
2. **Review the Critical and High SLA targets and the escalation path.** 671 of 678 missed.
3. **Cut handovers at intake.** Route by category to the resolving group; investigate
   Group 20's 91.7% pass-on rate.
4. **Manage "Awaiting User Info".** Confirm the SLA clock rule, then add reminders and
   auto-closure.
5. **Automate the fast repeat requests,** starting with Category 42, Symptom 534, and
   investigate the long-running Category 34 incidents by hand.
6. **Make symptom and configuration item mandatory at logging,** and retire the catch-all
   symptom.

## What this analysis cannot say

- Whether reassignment or waiting *causes* the delay. The data shows they go together.
- What the SLA targets are, or why the flag behaved differently in early March.
  `made_sla` is the source system's own flag.
- What the categories mean. Labels were anonymised by the publisher.
- Anything about customer satisfaction or cost per ticket, which need data this log does
  not contain.
