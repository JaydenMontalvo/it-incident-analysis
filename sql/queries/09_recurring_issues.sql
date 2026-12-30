-- Recurring issues: the same symptom in the same category, logged at least 50
-- times. problem_linked shows how many of those incidents were ever tied to a
-- problem record. A frequent issue with almost none linked is being fixed one
-- ticket at a time and is a candidate for root-cause work.
--
-- catch_all_symptom marks the single most common symptom code in the data. It
-- is on more than a third of all incidents across dozens of categories, so it
-- behaves like "other / not specified" and a row carrying it is a category
-- with no real symptom, not one repeating fault.

WITH ranked AS (
    SELECT
        category,
        symptom,
        resolve_hours,
        ROW_NUMBER() OVER (PARTITION BY category, symptom ORDER BY resolve_hours) AS rn,
        COUNT(*) OVER (PARTITION BY category, symptom)                            AS n
    FROM incidents
    WHERE resolve_hours IS NOT NULL AND category IS NOT NULL AND symptom IS NOT NULL
),
most_common AS (
    SELECT symptom
    FROM incidents
    WHERE symptom IS NOT NULL
    GROUP BY symptom
    ORDER BY COUNT(*) DESC
    LIMIT 1
),
medians AS (
    SELECT
        category,
        symptom,
        AVG(resolve_hours) FILTER (WHERE rn IN ((n + 1) / 2, (n + 2) / 2)) AS median_hours
    FROM ranked
    GROUP BY category, symptom
)
SELECT
    i.category,
    i.symptom,
    i.symptom = (SELECT symptom FROM most_common)  AS catch_all_symptom,
    COUNT(*)                                       AS incidents,
    SUM(i.problem_id IS NOT NULL)                  AS problem_linked,
    ROUND(100.0 * AVG(i.problem_id IS NOT NULL), 1) AS problem_linked_pct,
    ROUND(100.0 * AVG(1 - i.made_sla), 1)          AS sla_missed_pct,
    ROUND(m.median_hours, 1)                       AS median_resolve_hours,
    -- Total hours callers spent waiting on this issue, to rank by cost not count.
    ROUND(SUM(i.resolve_hours))                    AS total_resolve_hours
FROM incidents AS i
LEFT JOIN medians AS m
    ON m.category = i.category AND m.symptom = i.symptom
WHERE i.category IS NOT NULL AND i.symptom IS NOT NULL
GROUP BY i.category, i.symptom
HAVING COUNT(*) >= 50
ORDER BY incidents DESC;
