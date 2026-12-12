---
name: mcp-server-onboarding
description: Add or review an MCP server entry in Kiro for GitLab, Teradata, SQL Server or another system. Use when the user wants to connect a new MCP server, change mcp.json, or audit MCP safety.
---

# MCP server onboarding

1. Read `docs/research/mcp-gitlab-teradata-sqlserver.md` and the vendor documentation for the server. Confirm command, transport and auth.
2. Add one named entry to `.kiro/settings/mcp.json`. Start with `"disabled": true` and `"autoApprove": []`.
3. Pass credentials only through `${ENV_VAR}` in `env` or `headers`. Add the variable name to `.env.example`. Do not use `${VAR}` in `url` (not documented).
4. Prefer a read-only mode: GitLab read-only header, a read-only database account, a limited tool profile or role.
5. Add `disabledTools` for destructive tools.
6. Create an agent in `.kiro/agents/` with `tools` scoped to `@<server>` and `permissions.rules` that allow read tools and deny the rest.
7. Add a PreToolUse hook matching `@<server>` if the server accepts free-form SQL or commands.
8. Keep context small: enable the server only for the agent that needs it, keep the skill and steering descriptions to one line, and list only the tools the agent needs. Full tool schemas and docs load on demand.
9. Ask the user to test the connection with a harmless read call. Never test with write tools.
10. Parse all changed JSON before finishing.
