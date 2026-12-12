---
inclusion: always
---

# Tech

- Languages and formats: Markdown, JSON, YAML, SQL (Teradata SQL and T-SQL), Python 3 for helper scripts.
- Kiro formats: steering `.kiro/steering/*.md`, hooks `.kiro/hooks/*.json` (version "v1", PascalCase triggers), agents `.kiro/agents/*.json` (use `tools` and `permissions.rules`, not `allowedTools`), skills `.kiro/skills/<name>/SKILL.md`, MCP `.kiro/settings/mcp.json`.
- MCP servers: `gitlab` (official GitLab MCP, HTTP), `teradata` (`uvx teradata-mcp-server`), `sqlserver` (Data API builder SQL MCP over stdio).
- Validate JSON with `python3 -m json.tool <file>` and the YAML front matter of Markdown files with `yaml.safe_load` before committing.
- No build system and no test framework.
