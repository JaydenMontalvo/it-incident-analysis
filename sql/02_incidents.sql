-- One row per incident, built from the event log.
--
-- Events are ordered by the update counter, then by timestamp. A handful of
-- incidents have one row whose timestamp is out of sequence, and the counter is
-- the more reliable order.
--
-- The final event carries the outcome (who resolved it, final counts, SLA flag).
-- The first event carries how the incident was logged at intake. Comparing the two
-- shows which incidents were re-prioritised or re-categorised along the way.

DROP TABLE IF EXISTS incidents;

CREATE TABLE incidents AS
WITH ordered AS (
    SELECT
        e.*,
        ROW_NUMBER() OVER (
            PARTITION BY number ORDER BY sys_mod_count, sys_updated_at
        ) AS seq_first,
        ROW_NUMBER() OVER (
            PARTITION BY number ORDER BY sys_mod_count DESC, sys_updated_at DESC
        ) AS seq_last,
        COUNT(*) OVER (PARTITION BY number) AS event_count
    FROM incident_events AS e
),
first_event AS (
    SELECT number, priority AS first_priority, category AS first_category,
           assignment_group AS first_group
    FROM ordered
    WHERE seq_first = 1
),
waiting AS (
    -- Did the incident ever sit waiting on someone outside the resolver group?
    SELECT
        number,
        MAX(incident_state = 'Awaiting User Info') AS waited_on_user,
        MAX(incident_state IN ('Awaiting Vendor', 'Awaiting Problem', 'Awaiting Evidence'))
            AS waited_on_other
    FROM incident_events
    GROUP BY number
)
SELECT
    l.number,
    l.opened_at,
    l.resolved_at,
    l.closed_at,
    -- Hours from opening to resolution. NULL when the log has no resolution time.
    ROUND((JULIANDAY(l.resolved_at) - JULIANDAY(l.opened_at)) * 24.0, 2) AS resolve_hours,
    l.priority,
    CAST(SUBSTR(l.priority, 1, 1) AS INTEGER)                            AS priority_rank,
    l.impact,
    l.urgency,
    l.category,
    l.subcategory,
    l.symptom,
    l.cmdb_ci,
    l.contact_type,
    l.location,
    l.assignment_group,
    l.assigned_to,
    l.resolved_by,
    l.closed_code,
    l.made_sla,
    l.knowledge,
    l.reassignment_count,
    l.reopen_count,
    l.event_count,
    l.problem_id,
    l.rfc,
    l.caused_by,
    f.first_priority,
    f.first_category,
    f.first_group,
    f.first_priority <> l.priority                                       AS priority_changed,
    COALESCE(f.first_category <> l.category, 0)                          AS category_changed,
    w.waited_on_user,
    w.waited_on_other
FROM ordered AS l
JOIN first_event AS f USING (number)
JOIN waiting     AS w USING (number)
WHERE l.seq_last = 1;

CREATE UNIQUE INDEX idx_incidents_number ON incidents (number);
CREATE INDEX idx_incidents_opened ON incidents (opened_at);
CREATE INDEX idx_incidents_category ON incidents (category);
