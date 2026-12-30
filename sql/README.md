# SQL conventions

The queries are written for SQLite 3.35 or newer and use only standard features
(window functions, recursive CTEs, `FILTER`).

**Rounding.** Every `ROUND` adds `1e-9` to its argument first. Different SQLite versions
round a value that sits exactly on a half differently (for example a median of 42.05
hours becomes 42.1 in one version and 42.0 in another), because 42.05 has no exact binary
representation. The tiny offset pushes such ties upward in every version, so the results
are identical wherever the queries run. CI rebuilds the results on Linux and Windows and
fails if they differ from the committed ones.

**Medians and percentiles.** SQLite has no median function. Each query that needs one
ranks rows with `ROW_NUMBER()` and counts them with `COUNT(*) OVER`, then averages the
middle one or two rows (`rn IN ((n + 1) / 2, (n + 2) / 2)`). The 90th percentile is the
row at rank `(n * 9 + 9) / 10`, which is the smallest rank that is at least 90% of `n`.

**Resolution measures.** `resolve_hours` is the time from `opened_at` to `resolved_at`.
"Resolved within 24 hours" is always a share of incidents that have a resolution time;
1,556 incidents have none and are left out of that share.

**Booleans.** SQLite stores true and false as 1 and 0, so `AVG(condition)` is the share
of rows where the condition holds and `SUM(condition)` is their count.
