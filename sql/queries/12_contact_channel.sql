-- How do incidents reach the service desk? A desk that takes almost everything
-- by phone has little self-service deflection.

SELECT
    COALESCE(contact_type, 'Unknown')                   AS contact_type,
    COUNT(*)                                            AS incidents,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER () + 1e-9, 1)  AS share_pct,
    ROUND(100.0 * AVG(1 - made_sla) + 1e-9, 1)                 AS sla_missed_pct
FROM incidents
GROUP BY contact_type
ORDER BY incidents DESC;
