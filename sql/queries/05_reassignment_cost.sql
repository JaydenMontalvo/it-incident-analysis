-- What does "ticket bouncing" cost? Incidents grouped by how many times they
-- were reassigned, with the resolution time and SLA result for each group.

WITH bucketed AS (
    SELECT
        *,
        CASE
            WHEN reassignment_count = 0 THEN '0'
            WHEN reassignment_count = 1 THEN '1'
            WHEN reassignment_count = 2 THEN '2'
            ELSE '3 or more'
        END AS reassignments
    FROM incidents
),
ranked AS (
    SELECT
        reassignments,
        resolve_hours,
        ROW_NUMBER() OVER (PARTITION BY reassignments ORDER BY resolve_hours) AS rn,
        COUNT(*) OVER (PARTITION BY reassignments)                            AS n
    FROM bucketed
    WHERE resolve_hours IS NOT NULL
),
times AS (
    SELECT
        reassignments,
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours,
        MAX(resolve_hours) FILTER (WHERE rn = (n * 9 + 9) / 10)            AS p90_hours
    FROM ranked
    GROUP BY reassignments
)
SELECT
    b.reassignments,
    COUNT(*)                                             AS incidents,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER () + 1e-9, 1)   AS share_pct,
    ROUND(t.median_hours + 1e-9, 1)                             AS median_resolve_hours,
    ROUND(t.p90_hours + 1e-9, 1)                                AS p90_resolve_hours,
    ROUND(100.0 * AVG(CASE WHEN b.resolve_hours IS NOT NULL THEN b.resolve_hours <= 24 END) + 1e-9, 1)
                                                         AS resolved_within_24h_pct,
    ROUND(100.0 * AVG(1 - b.made_sla) + 1e-9, 1)                AS sla_missed_pct,
    SUM(1 - b.made_sla)                                  AS sla_missed
FROM bucketed AS b
JOIN times AS t USING (reassignments)
GROUP BY b.reassignments
ORDER BY b.reassignments;
