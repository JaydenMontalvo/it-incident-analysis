-- Open incidents at the end of each week, with the week's arrivals and
-- resolutions. A recursive CTE generates the calendar of week-ending Sundays so
-- that weeks with no activity still appear.
--
-- An incident counts as open at a point in time if it was opened on or before
-- it and not yet resolved. Where the log has no resolution time, the closing
-- time is used instead.

WITH RECURSIVE bounds AS (
    SELECT
        DATE(MIN(opened_at), 'weekday 0')                         AS first_week_end,
        DATE(MAX(COALESCE(resolved_at, closed_at)), 'weekday 0')  AS last_week_end
    FROM incidents
),
weeks (week_end) AS (
    SELECT first_week_end FROM bounds
    UNION ALL
    SELECT DATE(week_end, '+7 days')
    FROM weeks, bounds
    WHERE week_end < last_week_end
),
lifetimes AS (
    SELECT opened_at, COALESCE(resolved_at, closed_at) AS done_at
    FROM incidents
)
SELECT
    w.week_end,
    -- A week runs from Monday 00:00 (inclusive) to the next Monday 00:00 (exclusive).
    SUM(l.opened_at >= DATETIME(w.week_end, '-6 days')
        AND l.opened_at < DATETIME(w.week_end, '+1 day'))       AS opened,
    SUM(l.done_at >= DATETIME(w.week_end, '-6 days')
        AND l.done_at < DATETIME(w.week_end, '+1 day'))         AS resolved,
    SUM(l.opened_at < DATETIME(w.week_end, '+1 day')
        AND l.done_at >= DATETIME(w.week_end, '+1 day'))        AS open_at_week_end
FROM weeks AS w
CROSS JOIN lifetimes AS l
GROUP BY w.week_end
ORDER BY w.week_end;
