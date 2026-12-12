---
inclusion: always
---

# Structure

- `docs/research/` research notes with sources. Treat them as the reference for formats and server options.
- `.kiro/steering/` rules. `.kiro/hooks/` automation and `hooks/scripts/` helper scripts. `.kiro/agents/` custom agents. `.kiro/skills/` workflows. `.kiro/settings/mcp.json` MCP servers.
- `.env.example` lists environment variables. Real values live in a local `.env` or the shell, never in git.
- The two PDF files in the repository root are reference sources, summarized in `docs/research/agent-harness-context-engineering.md`. Do not edit, move or delete them.
- `docs/notes/` holds working state and large outputs (plan, findings). Keep it free of secrets and row-level data.
