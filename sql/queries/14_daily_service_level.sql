-- Day by day through the dense part of the extract: how fast incidents opened
-- that day were resolved, what the SLA flag says about them, and how many
-- incidents were closed that day.
--
-- Read together, the three columns show the flag coming apart from actual
-- speed. Closures almost stop from 10 to 23 March and 3,114 incidents are
-- closed on 24 March. Incidents opened in early March are flagged as missed in
-- bulk although they were resolved no more slowly than those around them.

WITH opened AS (
    SELECT
        DATE(opened_at)                                  AS day,
        COUNT(*)                                         AS opened,
        ROUND(100.0 * AVG(CASE WHEN resolve_hours IS NOT NULL THEN resolve_hours <= 24 END) + 1e-9, 1)
                                                         AS resolved_within_24h_pct,
        ROUND(100.0 * AVG(made_sla) + 1e-9, 1)                  AS sla_met_pct
    FROM incidents
    WHERE opened_at >= '2016-03-01' AND opened_at < '2016-06-01'
    GROUP BY day
),
closed AS (
    SELECT DATE(closed_at) AS day, COUNT(*) AS closed
    FROM incidents
    GROUP BY day
)
SELECT
    o.day,
    o.opened,
    o.resolved_within_24h_pct,
    o.sla_met_pct,
    COALESCE(c.closed, 0) AS closed
FROM opened AS o
LEFT JOIN closed AS c USING (day)
ORDER BY o.day;
