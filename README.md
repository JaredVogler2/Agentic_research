# Agentic_research

Research and ready-to-adopt configuration for using [Kiro](https://kiro.dev) and custom agents with MCP servers for GitLab, Teradata and SQL Server.

## Layout

| Path | Purpose |
|---|---|
| `docs/README.md` | Index of the research and of the files to adopt |
| `docs/research/kiro-optimal-usage.md` | Steering, hooks, agents, skills, MCP, permissions, specs, powers, with sources |
| `docs/research/mcp-gitlab-teradata-sqlserver.md` | Server options, auth, read-only safeguards, config snippets, with sources |

| `.kiro/steering/` | product, tech, structure, security, MCP usage (always), SQL conventions (`*.sql`), GitLab workflow (auto) |
| `.kiro/hooks/` | SQL write guard, secret guard, validate on save, SQL review, docs sync, plus `scripts/` |
| `.kiro/agents/` | `gitlab-agent`, `teradata-analyst`, `sqlserver-analyst`, `reviewer` (read-only) |
| `.kiro/skills/` | `gitlab-mr-review`, `teradata-query-optimization`, `sqlserver-query-tuning`, `mcp-server-onboarding` |
| `.kiro/settings/mcp.json` | `gitlab`, `gitlab-write`, `teradata`, `sqlserver`, all disabled until configured |
| `.env.example` | Environment variable names (copy to a git-ignored `.env`) |

## How to adopt

1. Read the two research documents.
2. Copy the `.kiro/` folder into your project root (or `~/.kiro/` for personal, global use).
3. Edit the GitLab host in `.kiro/settings/mcp.json`, set `"disabled": false` on the servers you use, and export the environment variables the MCP config references. Never put secrets in files.
4. Open the project in Kiro and trust the workspace so steering, agents and MCP config load.

## Notes

- Hook files use the current `.kiro/hooks/*.json` format, not the older `.kiro.hook` extension.
- The two PDF files in the repository root are unrelated to this setup and are not used by it.
- The hook scripts block with exit code 2. Test that behavior in your Kiro version, because the PreToolUse exit-code contract was not confirmed in the docs.
- Create `dab-config.json` locally for SQL Server (it is git-ignored). Check the Data API builder flags for your version.
