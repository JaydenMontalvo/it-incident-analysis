-- Pareto of incident categories: which few categories produce most of the work,
-- and how each one performs. cumulative_pct is the running share of all
-- incidents, largest category first.

WITH ranked AS (
    SELECT
        category,
        resolve_hours,
        ROW_NUMBER() OVER (PARTITION BY category ORDER BY resolve_hours) AS rn,
        COUNT(*) OVER (PARTITION BY category)                            AS n
    FROM incidents
    WHERE resolve_hours IS NOT NULL AND category IS NOT NULL
),
medians AS (
    SELECT
        category,
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours
    FROM ranked
    GROUP BY category
),
counts AS (
    SELECT
        category,
        COUNT(*)                             AS incidents,
        ROUND(100.0 * AVG(1 - made_sla) + 1e-9, 1)  AS sla_missed_pct,
        ROUND(100.0 * AVG(CASE WHEN resolve_hours IS NOT NULL THEN resolve_hours <= 24 END) + 1e-9, 1)
                                             AS resolved_within_24h_pct,
        SUM(resolve_hours > 24)              AS over_24h,
        SUM(1 - made_sla)                    AS sla_missed
    FROM incidents
    WHERE category IS NOT NULL
    GROUP BY category
)
SELECT
    ROW_NUMBER() OVER (ORDER BY c.incidents DESC, c.category)          AS rank,
    c.category,
    c.incidents,
    ROUND(100.0 * c.incidents / SUM(c.incidents) OVER () + 1e-9, 1)           AS share_pct,
    ROUND(
        100.0 * SUM(c.incidents) OVER (
            ORDER BY c.incidents DESC, c.category
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) / SUM(c.incidents) OVER () + 1e-9,
        1
    )                                                                  AS cumulative_pct,
    c.sla_missed,
    c.sla_missed_pct,
    c.resolved_within_24h_pct,
    c.over_24h,
    ROUND(m.median_hours + 1e-9, 1)                                           AS median_resolve_hours
FROM counts AS c
LEFT JOIN medians AS m USING (category)
ORDER BY rank;
