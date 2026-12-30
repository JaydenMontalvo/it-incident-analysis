-- Where do the slow incidents come from? Every incident with a resolution time
-- falls into one of four paths, by whether it was ever reassigned and whether
-- it ever waited on the caller. "Slow" means it took more than 24 hours to
-- resolve. share_of_slow_pct shows how much of all slow incidents each path
-- accounts for.

SELECT
    CASE WHEN reassignment_count = 0 THEN 'Not reassigned' ELSE 'Reassigned' END AS handling,
    CASE WHEN waited_on_user = 1 THEN 'Waited on caller' ELSE 'No wait on caller' END AS waiting,
    COUNT(*)                                                         AS incidents,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER () + 1e-9, 1)               AS share_of_incidents_pct,
    ROUND(100.0 * AVG(resolve_hours <= 24) + 1e-9, 1)                       AS resolved_within_24h_pct,
    SUM(resolve_hours > 24)                                          AS slow_incidents,
    ROUND(100.0 * SUM(resolve_hours > 24) / SUM(SUM(resolve_hours > 24)) OVER () + 1e-9, 1)
                                                                     AS share_of_slow_pct
FROM incidents
WHERE resolve_hours IS NOT NULL
GROUP BY handling, waiting
ORDER BY slow_incidents DESC;
