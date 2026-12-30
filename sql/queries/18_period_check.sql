-- Robustness check. Resolution speed changed a great deal between March and
-- May (see 16_weekly_resolution.sql), so a comparison across the whole extract
-- could simply be reflecting that. This repeats the main comparisons within
-- March alone and within May alone. A finding that holds in both months is not
-- an artefact of the change over time.
--
-- within_24h_pct is the share resolved within 24 hours, of incidents that have
-- a resolution time.

WITH scoped AS (
    SELECT
        *,
        CASE STRFTIME('%m', opened_at) WHEN '03' THEN 'march' ELSE 'may' END AS period
    FROM incidents
    WHERE resolve_hours IS NOT NULL
      AND (
          (opened_at >= '2016-03-01' AND opened_at < '2016-04-01')
          OR (opened_at >= '2016-05-01' AND opened_at < '2016-06-01')
      )
),
measures AS (
    SELECT period, 'Overall' AS measure, 'All incidents' AS grouping, 0 AS sort_key,
           resolve_hours
    FROM scoped
    UNION ALL
    SELECT period, 'Priority', priority, priority_rank, resolve_hours FROM scoped
    UNION ALL
    SELECT period, 'Times reassigned',
           CASE WHEN reassignment_count >= 3 THEN '3 or more'
                ELSE CAST(reassignment_count AS TEXT) END,
           MIN(reassignment_count, 3), resolve_hours
    FROM scoped
    UNION ALL
    SELECT period, 'Waited on caller',
           CASE waited_on_user WHEN 1 THEN 'Yes' ELSE 'No' END,
           waited_on_user, resolve_hours
    FROM scoped
)
SELECT
    measure,
    grouping,
    SUM(period = 'march')                                                     AS march_incidents,
    ROUND(100.0 * AVG(CASE WHEN period = 'march' THEN resolve_hours <= 24 END) + 1e-9, 1)
                                                                              AS march_within_24h_pct,
    SUM(period = 'may')                                                       AS may_incidents,
    ROUND(100.0 * AVG(CASE WHEN period = 'may' THEN resolve_hours <= 24 END) + 1e-9, 1)
                                                                              AS may_within_24h_pct
FROM measures
GROUP BY measure, grouping, sort_key
ORDER BY
    CASE measure WHEN 'Overall' THEN 0 WHEN 'Priority' THEN 1
                 WHEN 'Times reassigned' THEN 2 ELSE 3 END,
    sort_key;
