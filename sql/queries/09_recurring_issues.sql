-- Repeat issues: the same symptom in the same category, logged at least 50
-- times. problem_linked shows how many of those incidents were ever tied to a
-- problem record. A frequent issue with almost none linked is being fixed one
-- ticket at a time.
--
-- specific_symptom is 0 for two kinds of row that are not one identifiable
-- issue: incidents with no symptom recorded, shown as '(not recorded)', and the
-- single most common symptom code, which sits on more than a third of all
-- incidents across dozens of categories and behaves like "other".
--
-- opened_span_days is the time between the first and last such incident. A
-- large group opened within a few days is one event, not a recurring issue.

WITH most_common AS (
    SELECT symptom
    FROM incidents
    WHERE symptom IS NOT NULL
    GROUP BY symptom
    ORDER BY COUNT(*) DESC
    LIMIT 1
),
labelled AS (
    SELECT
        i.*,
        COALESCE(i.symptom, '(not recorded)') AS symptom_label,
        i.symptom IS NOT NULL
            AND i.symptom <> (SELECT symptom FROM most_common) AS specific_symptom
    FROM incidents AS i
    WHERE i.category IS NOT NULL
),
ranked AS (
    SELECT
        category,
        symptom_label,
        resolve_hours,
        ROW_NUMBER() OVER (PARTITION BY category, symptom_label ORDER BY resolve_hours) AS rn,
        COUNT(*) OVER (PARTITION BY category, symptom_label)                            AS n
    FROM labelled
    WHERE resolve_hours IS NOT NULL
),
medians AS (
    SELECT
        category,
        symptom_label,
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours
    FROM ranked
    GROUP BY category, symptom_label
)
SELECT
    l.category,
    l.symptom_label                                 AS symptom,
    MAX(l.specific_symptom)                         AS specific_symptom,
    COUNT(*)                                        AS incidents,
    SUM(l.problem_id IS NOT NULL)                   AS problem_linked,
    ROUND(100.0 * AVG(l.problem_id IS NOT NULL) + 1e-9, 1) AS problem_linked_pct,
    ROUND(m.median_hours + 1e-9, 1)                        AS median_resolve_hours,
    ROUND(100.0 * AVG(CASE WHEN l.resolve_hours IS NOT NULL THEN l.resolve_hours <= 24 END) + 1e-9, 1)
                                                    AS resolved_within_24h_pct,
    -- Total hours callers spent waiting on this issue, to rank by cost not count.
    ROUND(SUM(l.resolve_hours) + 1e-9)                     AS total_resolve_hours,
    ROUND(JULIANDAY(MAX(l.opened_at)) - JULIANDAY(MIN(l.opened_at)) + 1e-9)
                                                    AS opened_span_days
FROM labelled AS l
LEFT JOIN medians AS m
    ON m.category = l.category AND m.symptom_label = l.symptom_label
GROUP BY l.category, l.symptom_label
HAVING COUNT(*) >= 50
ORDER BY incidents DESC;
