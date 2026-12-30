-- SLA attainment by the day an incident was opened, for the dense part of the
-- extract. This is the check that shows the overall SLA figure is not one
-- steady rate: attainment sits near 4% for ten days in March and then jumps
-- overnight. A change that abrupt points at how the flag was recorded or
-- configured, not at a gradual change in performance.

SELECT
    DATE(opened_at)                    AS opened_day,
    COUNT(*)                           AS incidents,
    SUM(made_sla)                      AS sla_met,
    ROUND(100.0 * AVG(made_sla), 1)    AS sla_met_pct
FROM incidents
WHERE opened_at >= '2016-03-01' AND opened_at < '2016-06-01'
GROUP BY opened_day
ORDER BY opened_day;
