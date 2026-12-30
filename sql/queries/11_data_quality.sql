-- Data-quality checks. Each row is one check with the number of incidents (or
-- events) affected. These bound how far the other results can be trusted.

SELECT 'Incidents' AS check_name, COUNT(*) AS affected, 'Total rows in incidents' AS note
FROM incidents
UNION ALL
SELECT 'Events', COUNT(*), 'Total rows in incident_events' FROM incident_events
UNION ALL
SELECT 'No resolution time', COUNT(*),
       'resolved_at missing; left out of resolution-time figures'
FROM incidents WHERE resolved_at IS NULL
UNION ALL
SELECT 'Resolved before opened', COUNT(*), 'Negative resolution time'
FROM incidents WHERE resolved_at < opened_at
UNION ALL
SELECT 'Closed before resolved', COUNT(*), 'closed_at earlier than resolved_at'
FROM incidents WHERE closed_at < resolved_at
UNION ALL
SELECT 'No assignment group', COUNT(*), 'Left out of the group comparison'
FROM incidents WHERE assignment_group IS NULL
UNION ALL
SELECT 'No symptom', COUNT(*), 'Shown as (not recorded) in the repeat-issue analysis'
FROM incidents WHERE symptom IS NULL
UNION ALL
SELECT 'Symptom is the catch-all code', COUNT(*),
       'The most common symptom code, used across dozens of categories like "other"'
FROM incidents
WHERE symptom = (
    SELECT symptom FROM incidents WHERE symptom IS NOT NULL
    GROUP BY symptom ORDER BY COUNT(*) DESC LIMIT 1
)
UNION ALL
SELECT 'No category', COUNT(*), 'Left out of the category Pareto'
FROM incidents WHERE category IS NULL
UNION ALL
SELECT 'No configuration item', COUNT(*),
       'cmdb_ci almost never filled in, so analysis by affected system is not possible'
FROM incidents WHERE cmdb_ci IS NULL
UNION ALL
SELECT 'Opened outside March to May 2016', COUNT(*),
       'The extract is dense for 13 weeks and sparse afterwards, so months cannot be compared'
FROM incidents WHERE opened_at < '2016-03-01' OR opened_at >= '2016-06-01'
UNION ALL
SELECT 'Incident number below INC0000100', COUNT(*),
       'Numbering starts near zero on the first day, which suggests the log begins at go-live'
FROM incidents WHERE number < 'INC0000100'
UNION ALL
SELECT 'Not closed', COUNT(*), 'Incidents whose final state is not closed'
FROM incidents WHERE closed_at IS NULL
UNION ALL
SELECT 'Events with an unknown state', COUNT(*), 'State code -100 in the source, loaded as NULL'
FROM incident_events WHERE incident_state IS NULL
UNION ALL
SELECT 'Re-prioritised after logging', SUM(priority_changed), 'Final priority differs from first'
FROM incidents
UNION ALL
SELECT 'Re-categorised after logging', SUM(category_changed), 'Final category differs from first'
FROM incidents;
