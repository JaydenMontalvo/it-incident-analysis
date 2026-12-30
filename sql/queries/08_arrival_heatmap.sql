-- When do incidents arrive? Counts by day of week and hour of day, for
-- staffing. weekday is 1 = Monday .. 7 = Sunday.

SELECT
    CASE CAST(STRFTIME('%w', opened_at) AS INTEGER) WHEN 0 THEN 7
         ELSE CAST(STRFTIME('%w', opened_at) AS INTEGER) END  AS weekday,
    CAST(STRFTIME('%H', opened_at) AS INTEGER)                AS hour,
    COUNT(*)                                                  AS incidents
FROM incidents
GROUP BY weekday, hour
ORDER BY weekday, hour;
