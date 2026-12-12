---
name: sqlserver-query-tuning
description: Tune slow SQL Server T-SQL. Use when the user mentions SQL Server performance, execution plans, missing indexes, parameter sniffing, scans, key lookups or statistics.
---

# SQL Server query tuning

1. Get the query, the tables and row counts. Read schema with the read-only `sqlserver` tools.
2. Ask for the actual execution plan or `SET STATISTICS IO, TIME ON` output if the user has it.
3. Look for: table or index scans on large tables, key lookups, implicit conversions, non-sargable predicates (functions on columns), scalar functions in SELECT, and row estimate errors.
4. Rewrite non-sargable predicates (use range filters on dates instead of `YEAR(col) = n`).
5. Suggest indexes as text only (key columns, `INCLUDE` columns). Do not create them.
6. For parameter sniffing symptoms, discuss `OPTION (RECOMPILE)` or `OPTIMIZE FOR` trade-offs.
7. Return the rewritten T-SQL, what changed, and how to verify (compare reads and CPU time before and after).
