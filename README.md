# Agentic_research

Research and ready-to-adopt configuration for using [Kiro](https://kiro.dev) and custom agents with MCP servers for GitLab, Teradata and SQL Server.

## Layout

| Path | Purpose |
|---|---|
| `docs/README.md` | Index of the research and of the files to adopt |
| `docs/research/kiro-optimal-usage.md` | Steering, hooks, agents, skills, MCP, permissions, specs, powers, with sources |
| `docs/research/mcp-gitlab-teradata-sqlserver.md` | Server options, auth, read-only safeguards, config snippets, with sources |

Kiro configuration files (steering, hooks, agents, skills, MCP settings) are added under `.kiro/` in a follow-up change.

## How to adopt

1. Read the two research documents.
2. Copy the `.kiro/` folder into your project root (or `~/.kiro/` for personal, global use).
3. Export the environment variables the MCP config references. Never put secrets in files.
4. Open the project in Kiro and trust the workspace so steering, agents and MCP config load.

## Notes

- Hook files use the current `.kiro/hooks/*.json` format, not the older `.kiro.hook` extension.
- The two PDF files in the repository root are unrelated to this setup and are not used by it.
