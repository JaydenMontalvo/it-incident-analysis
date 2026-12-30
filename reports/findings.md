# Findings: where this service desk loses time

**Data:** 24,918 IT incidents from a ServiceNow audit log (UCI Machine Learning
Repository, CC BY 4.0), opened between 29 February 2016 and 16 February 2017.
**Method:** SQL over SQLite; every figure below comes from a query in
[`sql/queries`](../sql/queries) and its output in [`results`](results).

## Summary

Most incidents are handled quickly: the median is resolved in 22.1 hours, and the 54% that
are never reassigned have a median of 0.7 hours. The service level is lost in three
places.

1. **High-priority incidents almost never meet their SLA.** 7 of 678 Critical and High
   incidents did.
2. **Reassigned incidents and incidents waiting on the caller account for 80% of all SLA
   misses** while making up 53% of the volume.
3. **The same issues are fixed again and again without root-cause work.** Only 1.5% of
   incidents are linked to a problem record.

The data cannot show cause, only association, and the SLA targets themselves are not in
the extract. Each finding below says what was measured and what I would check next.

## 1. Service level falls as priority rises

| Priority | Incidents | Met SLA | Median resolve time |
|---|---:|---:|---:|
| 1 - Critical | 270 | 5 (1.9%) | 80.2 h |
| 2 - High | 408 | 2 (0.5%) | 38.2 h |
| 3 - Moderate | 23,466 | 15,145 (64.5%) | 21.6 h |
| 4 - Low | 774 | 651 (84.1%) | 5.0 h |

Overall 63.4% of incidents met SLA. Critical incidents take almost four times as long as
Moderate ones at the median, which is the opposite of what priority is for.

**Read with care.** High-priority targets are tighter, so some gap is expected, and 368
incidents were re-prioritised after logging. Neither explains 99% missing.

**Next step.** Pull the SLA definitions for priorities 1 and 2. Either the targets are
unachievable as written, or these incidents are not being routed and staffed differently
from routine ones. Query: [`02_sla_by_priority.sql`](../sql/queries/02_sla_by_priority.sql).

## 2. Reassignment and waiting on the caller

| Times reassigned | Share of incidents | Median resolve time | Missed SLA |
|---|---:|---:|---:|
| 0 | 54.4% | 0.7 h | 21.6% |
| 1 | 25.0% | 42.1 h | 42.9% |
| 2 | 9.2% | 103.0 h | 60.1% |
| 3 or more | 11.4% | 191.8 h | 75.0% |

Each extra handover goes with a large jump in resolution time. Separately, the 22.0% of
incidents that were ever put in "Awaiting User Info" have a median of 175.6 hours against
3.1 hours for the rest, and 70.7% of them miss SLA.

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

## 3. A few categories carry most of the work, and one carries the delay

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

## 4. Recurring issues are not reaching problem management

Grouping by category and symptom shows the same issues logged hundreds of times. Ranked
by total hours open, not by count:

| Issue | Incidents | Linked to a problem record | Median resolve time | Total hours open |
|---|---:|---:|---:|---:|
| Category 34, Symptom 491 | 218 | 0 (0.0%) | 910.2 h | 330,738 |
| Category 46, Symptom 491 | 1,016 | 30 (3.0%) | 28.0 h | 226,066 |
| Category 53, Symptom 491 | 1,270 | 3 (0.2%) | 18.4 h | 144,478 |
| Category 42, Symptom 491 | 718 | 17 (2.4%) | 6.4 h | 121,681 |
| Category 26, Symptom 491 | 1,265 | 3 (0.2%) | 3.0 h | 103,875 |

Across all incidents, 1.5% are linked to a problem record. Ranking by hours changes the
picture: Category 34 is only 218 incidents, but its median is 910 hours (38 days), 68.8%
miss SLA, and none has a problem record. A count-based top ten would never show it.

**Next step.** Open problem records for the top three issues and sample 20 incidents from
each to find the common cause. Query:
[`09_recurring_issues.sql`](../sql/queries/09_recurring_issues.sql).

## 5. The service desk runs on one team, by phone, in office hours

- **One group does the first-line work.** Group 70 resolved 9,444 incidents (37.9%) with a
  median of 0.3 hours. Specialist groups are far slower; Group 10 has a median of 402.4
  hours across 343 incidents and misses SLA on 74.9%.
- **Phone is 99.1% of contacts.** Self-service is 0.6% (158 incidents). The fast,
  high-volume categories above are the natural candidates for self-service or a
  knowledge-base article; only 14.3% of incidents used one.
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

## 6. Data quality limits what can be concluded

| Check | Incidents affected | Consequence |
|---|---:|---|
| No configuration item recorded | 24,864 (99.8%) | Cannot analyse by affected system |
| Symptom is the catch-all "Symptom 491" | 9,256 (37.1%) | Recurring-issue analysis is coarse |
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

1. **Review the Critical and High SLA targets and the escalation path.** 671 of 678 missed.
2. **Cut handovers at intake.** Route by category to the resolving group; investigate
   Group 20's 91.7% pass-on rate.
3. **Manage "Awaiting User Info".** Confirm the SLA clock rule, then add reminders and
   auto-closure.
4. **Open problem records for the top recurring issues,** starting with Category 34
   (longest-running) and Category 46 (most misses).
5. **Make symptom and configuration item mandatory at logging,** and retire the catch-all
   symptom.
6. **Offer self-service for the fast, high-volume categories.**

## What this analysis cannot say

- Whether reassignment or waiting *causes* the delay. The data shows they go together.
- What the SLA targets are. `made_sla` is the source system's own flag.
- What the categories mean. Labels were anonymised by the publisher.
- Anything about customer satisfaction or cost per ticket, which need data this log does
  not contain.
