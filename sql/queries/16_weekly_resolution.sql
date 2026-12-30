-- Resolution speed by the week an incident was opened, through the dense part
-- of the extract. Unlike the SLA flag this is not affected by when incidents
-- were closed, so it is the trend to trust.

WITH scoped AS (
    SELECT DATE(opened_at, 'weekday 0') AS week_end, resolve_hours, made_sla
    FROM incidents
    WHERE opened_at >= '2016-02-29' AND opened_at < '2016-06-06'
),
ranked AS (
    SELECT
        week_end,
        resolve_hours,
        ROW_NUMBER() OVER (PARTITION BY week_end ORDER BY resolve_hours) AS rn,
        COUNT(*) OVER (PARTITION BY week_end)                            AS n
    FROM scoped
    WHERE resolve_hours IS NOT NULL
),
medians AS (
    SELECT
        week_end,
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours
    FROM ranked
    GROUP BY week_end
)
SELECT
    s.week_end,
    COUNT(*)                                                             AS opened,
    ROUND(m.median_hours + 1e-9, 1)                                             AS median_resolve_hours,
    ROUND(100.0 * AVG(CASE WHEN s.resolve_hours IS NOT NULL THEN s.resolve_hours <= 24 END) + 1e-9, 1)
                                                                         AS resolved_within_24h_pct,
    ROUND(100.0 * AVG(s.made_sla) + 1e-9, 1)                                    AS sla_met_pct
FROM scoped AS s
JOIN medians AS m USING (week_end)
GROUP BY s.week_end
ORDER BY s.week_end;
