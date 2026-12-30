-- Does the service desk meet its targets where it matters most?
-- SLA attainment and resolution time for each priority level.

WITH ranked AS (
    SELECT
        priority,
        resolve_hours,
        ROW_NUMBER() OVER (PARTITION BY priority ORDER BY resolve_hours) AS rn,
        COUNT(*) OVER (PARTITION BY priority)                            AS n
    FROM incidents
    WHERE resolve_hours IS NOT NULL
),
times AS (
    SELECT
        priority,
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours,
        MAX(resolve_hours) FILTER (WHERE rn = (n * 9 + 9) / 10)            AS p90_hours
    FROM ranked
    GROUP BY priority
)
SELECT
    i.priority,
    COUNT(*)                                             AS incidents,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)   AS share_pct,
    SUM(i.made_sla)                                      AS sla_met,
    ROUND(100.0 * AVG(i.made_sla), 1)                    AS sla_met_pct,
    ROUND(t.median_hours, 1)                             AS median_resolve_hours,
    ROUND(t.p90_hours, 1)                                AS p90_resolve_hours
FROM incidents AS i
JOIN times AS t USING (priority)
GROUP BY i.priority
ORDER BY i.priority;
