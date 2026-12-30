-- Routing at intake: for each group that was the first to be assigned at least
-- 300 incidents, how many it kept and how many were passed on. A group that
-- passes on nearly everything is acting as a dispatch queue, and each pass adds
-- a handover.

SELECT
    COALESCE(first_group, '(none at logging)')            AS first_group,
    COUNT(*)                                              AS incidents,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER () + 1e-9, 1)    AS share_pct,
    SUM(reassignment_count >= 1)                          AS reassigned,
    ROUND(100.0 * AVG(reassignment_count >= 1) + 1e-9, 1)        AS reassigned_pct,
    ROUND(100.0 * AVG(COALESCE(assignment_group = first_group, 0)) + 1e-9, 1)
                                                          AS closed_by_same_group_pct
FROM incidents
GROUP BY first_group
HAVING COUNT(*) >= 300
ORDER BY incidents DESC;
