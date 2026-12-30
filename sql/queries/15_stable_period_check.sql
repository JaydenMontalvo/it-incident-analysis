-- Robustness check. The first four weeks of the extract have abnormally low SLA
-- attainment (see 14_daily_service_level.sql). This repeats the main
-- comparisons for two periods side by side, so each finding can be read
-- without the anomaly:
--   early  = opened before 28 March 2016
--   stable = opened 28 March to 31 May 2016
-- Incidents opened after May are too few to form a third group and are left out.

WITH scoped AS (
    SELECT
        *,
        CASE WHEN opened_at < '2016-03-28' THEN 'early' ELSE 'stable' END AS period
    FROM incidents
    WHERE opened_at < '2016-06-01'
),
measures AS (
    SELECT period, 'Overall' AS measure, 'All incidents' AS grouping, 0 AS sort_key, made_sla
    FROM scoped
    UNION ALL
    SELECT period, 'Priority', priority, priority_rank, made_sla FROM scoped
    UNION ALL
    SELECT period, 'Times reassigned',
           CASE WHEN reassignment_count >= 3 THEN '3 or more'
                ELSE CAST(reassignment_count AS TEXT) END,
           MIN(reassignment_count, 3), made_sla
    FROM scoped
    UNION ALL
    SELECT period, 'Waited on caller',
           CASE waited_on_user WHEN 1 THEN 'Yes' ELSE 'No' END,
           waited_on_user, made_sla
    FROM scoped
)
SELECT
    measure,
    grouping,
    SUM(period = 'early')                                               AS early_incidents,
    ROUND(100.0 * AVG(CASE WHEN period = 'early' THEN 1 - made_sla END), 1)
                                                                        AS early_sla_missed_pct,
    SUM(period = 'stable')                                              AS stable_incidents,
    ROUND(100.0 * AVG(CASE WHEN period = 'stable' THEN 1 - made_sla END), 1)
                                                                        AS stable_sla_missed_pct
FROM measures
GROUP BY measure, grouping, sort_key
ORDER BY
    CASE measure WHEN 'Overall' THEN 0 WHEN 'Priority' THEN 1
                 WHEN 'Times reassigned' THEN 2 ELSE 3 END,
    sort_key;
