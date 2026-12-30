-- What does the made_sla flag actually measure? Each row is one piece of
-- evidence: `matching` out of `incidents`.
--
-- Together they show that the flag is decided when an incident is CLOSED, that
-- closure normally happens automatically five days after resolution, and that
-- a two-week gap in closures ending in a bulk close on 24 March 2016 flagged
-- thousands of quickly resolved incidents as missed. The flag is therefore not
-- a measure of how fast the service desk resolved anything.

WITH flips AS (
    -- The event on which made_sla changes from met to missed, per incident.
    SELECT number, incident_state
    FROM (
        SELECT
            number,
            incident_state,
            made_sla,
            LAG(made_sla) OVER (PARTITION BY number ORDER BY sys_mod_count, sys_updated_at)
                AS previous
        FROM incident_events
    )
    WHERE previous = 1 AND made_sla = 0
),
lag_days AS (
    SELECT number, ROUND(JULIANDAY(closed_at) - JULIANDAY(resolved_at) + 1e-9, 2) AS close_lag_days
    FROM incidents
    WHERE resolved_at IS NOT NULL
)
SELECT 1 AS step,
       'Flag turns to missed on the closing update' AS check_name,
       (SELECT COUNT(*) FROM incidents WHERE made_sla = 0) AS incidents,
       (SELECT COUNT(*) FROM flips WHERE incident_state = 'Closed') AS matching,
       'Of all incidents flagged as missed' AS note
UNION ALL
SELECT 2, 'Closed 5 days after resolution (within 0.1 of a day)',
       (SELECT COUNT(*) FROM lag_days),
       (SELECT COUNT(*) FROM lag_days WHERE close_lag_days BETWEEN 4.9 AND 5.1),
       'Of incidents with a resolution time: closure is automatic'
UNION ALL
SELECT 3, 'Moderate: flag equals "open to close took over 9 days"',
       COUNT(*),
       SUM((JULIANDAY(closed_at) - JULIANDAY(opened_at) > 9) = (1 - made_sla)),
       'A 9-day open-to-close rule reproduces the flag for Moderate priority'
FROM incidents WHERE priority_rank = 3
UNION ALL
SELECT 4, 'Closed on 10 to 23 March 2016 (14 days)',
       COUNT(*), SUM(closed_at >= '2016-03-10' AND closed_at < '2016-03-24'),
       'Of incidents closed in March: closures all but stop'
FROM incidents WHERE closed_at >= '2016-03-01' AND closed_at < '2016-04-01'
UNION ALL
SELECT 5, 'Closed on 24 March 2016 (one day)',
       COUNT(*), SUM(DATE(closed_at) = '2016-03-24'),
       'Of incidents closed in March: the backlog of closures is cleared at once'
FROM incidents WHERE closed_at >= '2016-03-01' AND closed_at < '2016-04-01'
UNION ALL
SELECT 6, 'Resolved within 1 hour but flagged missed, opened before 16 March',
       COUNT(*), SUM(1 - made_sla),
       'Fast resolutions caught by the closure gap'
FROM incidents WHERE resolve_hours <= 1 AND opened_at < '2016-03-16'
UNION ALL
SELECT 7, 'Resolved within 1 hour but flagged missed, opened 16 March or later',
       COUNT(*), SUM(1 - made_sla),
       'The same check outside the closure gap'
FROM incidents WHERE resolve_hours <= 1 AND opened_at >= '2016-03-16'
UNION ALL
SELECT 8, 'Critical or High, resolved within 4 hours, flagged missed',
       COUNT(*), SUM(1 - made_sla),
       'With a 5-day automatic close, short targets cannot be met on open-to-close time'
FROM incidents WHERE resolve_hours <= 4 AND priority_rank <= 2
ORDER BY step;
