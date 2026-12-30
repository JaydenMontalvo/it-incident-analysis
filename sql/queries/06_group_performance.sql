-- Resolver groups that held at least 200 incidents at closure, with their workload and
-- service level. Small groups are left out because a percentage of a handful
-- of tickets says little.

WITH ranked AS (
    SELECT
        assignment_group,
        resolve_hours,
        ROW_NUMBER() OVER (PARTITION BY assignment_group ORDER BY resolve_hours) AS rn,
        COUNT(*) OVER (PARTITION BY assignment_group)                            AS n
    FROM incidents
    WHERE resolve_hours IS NOT NULL AND assignment_group IS NOT NULL
),
medians AS (
    SELECT
        assignment_group,
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours
    FROM ranked
    GROUP BY assignment_group
)
SELECT
    i.assignment_group,
    COUNT(*)                                   AS incidents,
    ROUND(m.median_hours + 1e-9, 1)                   AS median_resolve_hours,
    ROUND(100.0 * AVG(CASE WHEN i.resolve_hours IS NOT NULL THEN i.resolve_hours <= 24 END) + 1e-9, 1)
                                               AS resolved_within_24h_pct,
    ROUND(100.0 * AVG(1 - i.made_sla) + 1e-9, 1)      AS sla_missed_pct,
    ROUND(AVG(i.reassignment_count) + 1e-9, 2)        AS avg_reassignments,
    ROUND(100.0 * AVG(i.reopen_count > 0) + 1e-9, 1)  AS reopened_pct
FROM incidents AS i
JOIN medians AS m USING (assignment_group)
WHERE i.assignment_group IS NOT NULL
GROUP BY i.assignment_group
HAVING COUNT(*) >= 200
ORDER BY incidents DESC;
