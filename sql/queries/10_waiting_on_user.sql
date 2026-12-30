-- How much of the delay is the service desk waiting for the caller to reply?
-- Compares incidents that were ever put in "Awaiting User Info" with those that
-- were not.

WITH ranked AS (
    SELECT
        waited_on_user,
        resolve_hours,
        ROW_NUMBER() OVER (PARTITION BY waited_on_user ORDER BY resolve_hours) AS rn,
        COUNT(*) OVER (PARTITION BY waited_on_user)                            AS n
    FROM incidents
    WHERE resolve_hours IS NOT NULL
),
medians AS (
    SELECT
        waited_on_user,
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours
    FROM ranked
    GROUP BY waited_on_user
)
SELECT
    CASE i.waited_on_user WHEN 1 THEN 'Waited on caller' ELSE 'Never waited on caller' END
                                                        AS path,
    COUNT(*)                                            AS incidents,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER () + 1e-9, 1)  AS share_pct,
    ROUND(m.median_hours + 1e-9, 1)                            AS median_resolve_hours,
    ROUND(100.0 * AVG(CASE WHEN i.resolve_hours IS NOT NULL THEN i.resolve_hours <= 24 END) + 1e-9, 1)
                                                        AS resolved_within_24h_pct,
    ROUND(100.0 * AVG(1 - i.made_sla) + 1e-9, 1)               AS sla_missed_pct
FROM incidents AS i
JOIN medians AS m USING (waited_on_user)
GROUP BY i.waited_on_user
ORDER BY i.waited_on_user;
