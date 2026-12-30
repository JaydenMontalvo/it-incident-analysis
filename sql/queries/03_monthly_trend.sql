-- Monthly volume and service level. Opened and resolved counts are computed
-- separately (an incident opened in March may be resolved in April) and joined
-- on the month.

WITH opened AS (
    SELECT
        STRFTIME('%Y-%m', opened_at)          AS month,
        COUNT(*)                              AS opened,
        ROUND(100.0 * AVG(made_sla) + 1e-9, 1)       AS sla_met_pct
    FROM incidents
    GROUP BY month
),
resolved AS (
    SELECT STRFTIME('%Y-%m', resolved_at) AS month, COUNT(*) AS resolved
    FROM incidents
    WHERE resolved_at IS NOT NULL
    GROUP BY month
),
ranked AS (
    SELECT
        STRFTIME('%Y-%m', opened_at) AS month,
        resolve_hours,
        ROW_NUMBER() OVER (
            PARTITION BY STRFTIME('%Y-%m', opened_at) ORDER BY resolve_hours
        ) AS rn,
        COUNT(*) OVER (PARTITION BY STRFTIME('%Y-%m', opened_at)) AS n
    FROM incidents
    WHERE resolve_hours IS NOT NULL
),
medians AS (
    SELECT
        month,
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours
    FROM ranked
    GROUP BY month
)
SELECT
    o.month,
    o.opened,
    COALESCE(r.resolved, 0)      AS resolved,
    o.sla_met_pct,
    ROUND(m.median_hours + 1e-9, 1)     AS median_resolve_hours
FROM opened AS o
LEFT JOIN resolved AS r USING (month)
LEFT JOIN medians  AS m USING (month)
ORDER BY o.month;
