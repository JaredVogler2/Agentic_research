---
name: teradata-query-optimization
description: Tune slow Teradata SQL. Use when the user mentions Teradata performance, EXPLAIN output, spool space, product joins, primary index, partitioning or statistics.
---

# Teradata query optimization

1. Get the query and the tables. Read column and index information with the read-only `teradata` tools.
2. Run `EXPLAIN` (read-only) and look for: product joins, "no confidence" estimates, large redistribution, full-table scans, spool-heavy steps.
3. Check joins use the primary index or matching columns with matching data types. Mismatched types force conversions.
4. Check filters allow partition elimination. Remove functions applied to partition or index columns.
5. Suggest `COLLECT STATISTICS` on join and filter columns as text only. Do not run it.
6. Use `QUALIFY` instead of nested `ROW_NUMBER()` subqueries. Prefer `SAMPLE` or `TOP` for exploration.
7. Return the rewritten SQL, what changed, and the expected effect on the plan. Mention how to confirm (compare EXPLAIN, check `dbc.qrylog` for CPU and IO).
