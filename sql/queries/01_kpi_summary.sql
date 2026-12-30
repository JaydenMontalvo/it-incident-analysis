-- Headline service-desk KPIs for the whole period, as one row.
--
-- Median and 90th percentile are reported next to the mean because resolution
-- time is heavily skewed: a few very old incidents drag the mean far above what
-- a typical caller experiences.

WITH ranked AS (
    SELECT
        resolve_hours,
        ROW_NUMBER() OVER (ORDER BY resolve_hours) AS rn,
        COUNT(*) OVER ()                           AS n
    FROM incidents
    WHERE resolve_hours IS NOT NULL
),
percentiles AS (
    SELECT
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours,
        MAX(resolve_hours) FILTER (WHERE rn = (n * 9 + 9) / 10)            AS p90_hours,
        AVG(resolve_hours)                                                 AS mean_hours
    FROM ranked
)
SELECT
    COUNT(*)                                                      AS incidents,
    DATE(MIN(i.opened_at))                                        AS first_opened,
    DATE(MAX(i.opened_at))                                        AS last_opened,
    ROUND(p.median_hours + 1e-9, 1)                                      AS median_resolve_hours,
    ROUND(p.p90_hours + 1e-9, 1)                                         AS p90_resolve_hours,
    ROUND(p.mean_hours + 1e-9, 1)                                        AS mean_resolve_hours,
    ROUND(100.0 * AVG(CASE WHEN i.resolve_hours IS NOT NULL THEN i.resolve_hours <= 24 END) + 1e-9, 1)
                                                                  AS resolved_within_24h_pct,
    ROUND(100.0 * AVG(i.made_sla) + 1e-9, 1)                             AS sla_met_pct,
    ROUND(100.0 * AVG(i.reopen_count > 0) + 1e-9, 1)                     AS reopened_pct,
    ROUND(100.0 * AVG(i.reassignment_count >= 1) + 1e-9, 1)              AS reassigned_pct,
    ROUND(100.0 * AVG(i.reassignment_count >= 2) + 1e-9, 1)              AS bounced_pct,
    -- Proxy for first-touch resolution: never reassigned and never reopened.
    ROUND(100.0 * AVG(i.reassignment_count = 0 AND i.reopen_count = 0) + 1e-9, 1)
                                                                  AS first_touch_pct,
    ROUND(100.0 * AVG(i.category_changed) + 1e-9, 1)                     AS recategorised_pct,
    ROUND(100.0 * AVG(i.knowledge) + 1e-9, 1)                            AS knowledge_used_pct,
    ROUND(100.0 * AVG(i.problem_id IS NOT NULL) + 1e-9, 1)               AS problem_linked_pct
FROM incidents AS i
CROSS JOIN percentiles AS p;
