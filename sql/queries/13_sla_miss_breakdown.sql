-- Where do the missed SLAs come from? Every incident falls into one of four
-- paths, by whether it was ever reassigned and whether it ever waited on the
-- caller. share_of_misses_pct shows how much of the total each path accounts for.

SELECT
    CASE WHEN reassignment_count = 0 THEN 'Not reassigned' ELSE 'Reassigned' END AS handling,
    CASE WHEN waited_on_user = 1 THEN 'Waited on caller' ELSE 'No wait on caller' END AS waiting,
    COUNT(*)                                                        AS incidents,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)              AS share_of_incidents_pct,
    SUM(1 - made_sla)                                               AS sla_missed,
    ROUND(100.0 * AVG(1 - made_sla), 1)                             AS sla_missed_pct,
    ROUND(100.0 * SUM(1 - made_sla) / SUM(SUM(1 - made_sla)) OVER (), 1)
                                                                    AS share_of_misses_pct
FROM incidents
GROUP BY handling, waiting
ORDER BY sla_missed DESC;
