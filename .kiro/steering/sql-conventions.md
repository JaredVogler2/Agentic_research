---
inclusion: fileMatch
fileMatchPattern: "**/*.sql"
---

# SQL conventions

Identify the dialect first (Teradata or SQL Server) from the folder, file header comment or user statement. If unclear, ask.

| Topic | Teradata | SQL Server (T-SQL) |
|---|---|---|
| Limit rows | `SELECT TOP n` or `SAMPLE n` | `SELECT TOP (n)` or `OFFSET ... FETCH` |
| Identifiers | `database.table`, double quotes | `database.schema.table`, brackets `[name]` |
| Current time | `CURRENT_TIMESTAMP` | `SYSDATETIME()`, `GETDATE()` |
| Date math | `date + INTERVAL '1' DAY`, `ADD_MONTHS` | `DATEADD`, `DATEDIFF` |
| Null handling | `COALESCE`, `ZEROIFNULL`, `NULLIFZERO` | `COALESCE`, `ISNULL` |
| Row numbering | `QUALIFY ROW_NUMBER() OVER (...) = 1` | CTE or subquery filtering `ROW_NUMBER()` |
| Statistics and plans | `COLLECT STATISTICS`, `EXPLAIN` | `SET STATISTICS IO, TIME ON`, actual execution plan |
| Concurrency hint | `LOCKING ROW FOR ACCESS` | `WITH (NOLOCK)` only if the user accepts dirty reads |
| Variables and batches | macros, BTEQ | `DECLARE`, `GO` batches |

Rules for both:

- Uppercase keywords, lowercase snake_case names, one clause per line, explicit column lists (no `SELECT *` outside exploration).
- Use explicit `JOIN ... ON`. Filter on indexed or partitioned columns first (Teradata primary index and partition columns, SQL Server index keys).
- Avoid functions on filtered columns, because they block index or partition use.
- Never run `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `DROP`, `ALTER`, `TRUNCATE` or `EXEC` through MCP without confirmation.
- Put the target system and purpose in a header comment.
