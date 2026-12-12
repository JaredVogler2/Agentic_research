---
inclusion: fileMatch
fileMatchPattern: "**/*.sql"
---

# SQL gotchas

Add a line here each time a query goes wrong. Keep it short.

- Teradata: `SELECT TOP n` without `ORDER BY` returns arbitrary rows. `SAMPLE` is random. Neither proves absence of data.
- Teradata: `COLLECT STATISTICS` and `BT`/`ET` change state. They are blocked by `sql_guard.py`.
- SQL Server: `SELECT TOP (n)` without `ORDER BY` is not deterministic. `NOLOCK` can return dirty or duplicate rows.
- SQL Server: implicit conversions on a filtered column block index seeks. Match literal types to column types.
- Both: a bounded exploration query is not a count. Use `COUNT(*)` with the filter, not the sample size.
- Both: a SQL file run from a shell is scanned for write statements. Keep write scripts out of agent-run paths.
