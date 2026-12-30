-- Raw event log, one row per update to an incident.
-- Loaded by src/incident_analysis/load.py, which turns '?' into NULL and
-- day-first timestamps ('29/2/2016 01:16') into ISO text ('2016-02-29 01:16:00')
-- so that they sort and compare correctly as strings.

DROP TABLE IF EXISTS incident_events;

CREATE TABLE incident_events (
    number                TEXT    NOT NULL,   -- incident id, e.g. INC0000045
    incident_state        TEXT,               -- New, Active, Awaiting ..., Resolved, Closed
    active                INTEGER NOT NULL,   -- 0/1
    reassignment_count    INTEGER NOT NULL,   -- times the group or assignee changed so far
    reopen_count          INTEGER NOT NULL,   -- times a resolution was rejected so far
    sys_mod_count         INTEGER NOT NULL,   -- number of updates so far
    made_sla              INTEGER NOT NULL,   -- 0/1: within its service-level target
    caller_id             TEXT,
    opened_by             TEXT,
    opened_at             TEXT    NOT NULL,
    sys_created_by        TEXT,
    sys_created_at        TEXT,
    sys_updated_by        TEXT,
    sys_updated_at        TEXT    NOT NULL,
    contact_type          TEXT,
    location              TEXT,
    category              TEXT,
    subcategory           TEXT,
    symptom               TEXT,
    cmdb_ci               TEXT,               -- affected configuration item
    impact                TEXT,
    urgency               TEXT,
    priority              TEXT,               -- '1 - Critical' .. '4 - Low'
    assignment_group      TEXT,
    assigned_to           TEXT,
    knowledge             INTEGER NOT NULL,   -- 0/1: a knowledge-base article was used
    priority_confirmation INTEGER NOT NULL,   -- 0/1
    notify                TEXT,
    problem_id            TEXT,               -- linked problem record, if any
    rfc                   TEXT,               -- linked change request, if any
    vendor                TEXT,
    caused_by             TEXT,               -- change request blamed for the incident
    closed_code           TEXT,
    resolved_by           TEXT,
    resolved_at           TEXT,
    closed_at             TEXT
);

CREATE INDEX idx_events_number ON incident_events (number, sys_updated_at, sys_mod_count);
