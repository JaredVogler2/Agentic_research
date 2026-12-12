# MCP servers for GitLab, Teradata and SQL Server

Findings from the vendor documentation listed under Sources. Config snippets use `${ENV_VAR}` references only.

## GitLab (official GitLab MCP server)

- Built into GitLab (Free, Premium, Ultimate; GitLab.com, Self-Managed, Dedicated). Endpoint: `https://<gitlab-host>/api/v4/mcp`. HTTP transport is recommended. Stdio via `mcp-remote` needs Node.js 20 or later.
- Prerequisite: an administrator must allow MCP access (top-level group on GitLab.com, instance on Self-Managed).
- Auth: OAuth 2.0 with Dynamic Client Registration (token scope `mcp`), or a fine-grained personal access token with the MCP tool resource and Execute permission. Each tool also needs the matching resource permission (for example Merge Request plus Create). Legacy personal, project and group access tokens are not accepted. The GitLab page names Kiro as a client: "use the previous example", meaning the plain HTTP config below.
- Headers that matter:
  - `X-Gitlab-Mcp-Server-Read-Only: true` lists and runs only tools marked read-only and not destructive.
  - `X-Gitlab-Enabled-Mcp-Server-Toolsets: core,merge_requests,work_items,repository,ci` limits tool groups. Opt-in toolsets: `wikis`, `code_security`, `orbit`. An unknown name returns HTTP 400.
  - `X-Gitlab-Mcp-Server-Tool-Name-Prefix` (max 32 characters) avoids name clashes.
  - `X-Gitlab-Namespace-Id` applies group or project tool rules (Premium and Ultimate).
- GitLab can record an audit event for each MCP tool call.
- GitLab warns that the user is responsible for guarding against prompt injection, so use the tools only on GitLab objects you trust.

Kiro config (read-only by default):

```json
{
  "mcpServers": {
    "gitlab": {
      "url": "https://${GITLAB_HOST}/api/v4/mcp",
      "headers": {
        "X-Gitlab-Mcp-Server-Read-Only": "true",
        "X-Gitlab-Enabled-Mcp-Server-Toolsets": "core,merge_requests,work_items,repository,ci"
      }
    }
  }
}
```

Note: whether `${VAR}` expands inside `url` is not stated in the Kiro docs (they document it for `env` and `headers`), so replace `${GITLAB_HOST}` with the literal host in your local copy. The first connection opens a browser for OAuth. For write work, use a second server entry (for example `gitlab-write`) without the read-only header and keep its tools on `ask`.

## Teradata (Teradata/teradata-mcp-server)

- Open source, built on FastMCP, installed from PyPI as `teradata-mcp-server`. Requires Python 3.12 or later when installed with pip, or `uv`. Quick start command: `uvx teradata-mcp-server`.
- Connection: `DATABASE_URI=teradata://<user>:<password>@<host>:1025/<database>`. Because the password sits in the URI, set the whole URI as an environment variable outside the repo and reference it with `${DATABASE_URI}`.
- Transports: stdio (default for local use), streamable-http, sse. Options include `--profile`, `--mcp_transport`, `--auth_mode`.
- Tool families: `base` (for example `base_readQuery`, `base_tableList`, `base_tablePreview`), `dba`, `sec`, `bar`, `qlty`, `plot`, `rag`, `tdvs`, `fs`, `tdml`. Use `--profile` to load only the families a role needs (docs show `dba` and `dataScientist`; `all` loads everything). Pick the smallest profile.
- Safeguards documented: configurable `DEFAULT_ROW_LIMIT` and `MAX_ROW_LIMIT`, Guard Mode (multi-step confirmation) for destructive `bar_*` and `sec_*` tools, response caching, server-side hooks for audit and rate limiting.
- Governance: every tool call is tagged with a QueryBand (`APPLICATION=teradata-mcp-server`, `TOOL_NAME`, and others) visible in `dbc.qrylog`. Service-account mode uses a proxy user (`GRANT CONNECT THROUGH`) so end users keep their own RBAC. Application-user mode (default) means anyone reaching the server inherits that user's rights.
- Remote deployment: HTTP requires `AUTH_MODE` of `basic` or an OAuth mode. `AUTH_MODE=none` is for local use only. The security guide marks `oauth` as not implemented and `basic` as beta. Put it behind TLS.
- The README says the server can be driven by an Agent Skill for semantic layers.

Kiro config (local stdio, least privilege):

```json
{
  "mcpServers": {
    "teradata": {
      "command": "uvx",
      "args": ["teradata-mcp-server", "--profile", "dataScientist"],
      "env": { "DATABASE_URI": "${TERADATA_DATABASE_URI}" },
      "autoApprove": [],
      "disabledTools": []
    }
  }
}
```

Verify profile names with `teradata-mcp-server --help` for the installed version before relying on them. Connect with a database user that has only SELECT rights on the needed databases; the MCP server cannot be safer than that account. Add `disabledTools` entries for any `bar_*`, `sec_*` or write tools you do not need.

## SQL Server

Two options were found. Only the first was verified against official documentation.

1. **SQL MCP Server in Data API builder (Microsoft).** Available from DAB 1.7 (2.0 recommended). A JSON config defines the connection, the exposed tables, views and stored procedures, and per-entity permissions (RBAC). Supports streamable HTTP and stdio (`dab start --mcp-stdio role:<role-name>`, default role `anonymous`). Because access is limited to configured entities and roles, it is the safer choice for agents. Debug with `npx -y @modelcontextprotocol/inspector http://localhost:5000/mcp`.
2. **Azure-Samples/SQL-AI-samples `MssqlMcp`.** Referenced by Microsoft sample repos, but the README pages tried (`.../MssqlMcp/Node/README.md`, `.../MssqlMcp`) returned 404 at research time, so its tools, flags and auth were not verified. Check the repo before adopting it. It is a sample, not a supported product.

Kiro config pattern for DAB over stdio (DAB config file and connection string stay outside git; the connection string is read from an environment variable inside `dab-config.json` as `@env('MSSQL_CONNECTION_STRING')`):

```json
{
  "mcpServers": {
    "sqlserver": {
      "command": "dab",
      "args": ["start", "--mcp-stdio", "role:reader", "--config", "dab-config.json"],
      "env": { "MSSQL_CONNECTION_STRING": "${MSSQL_CONNECTION_STRING}" }
    }
  }
}
```

The `role:reader` role, the `--config` flag and the `@env()` syntax follow general DAB conventions and need to be confirmed against the DAB docs for your version; the MCP overview page only showed `--mcp-stdio` and `role:<role-name>`. Define the `reader` role in `dab-config.json` with `read` actions only, and connect with a SQL login or managed identity that has `db_datareader` only.

## Cross-cutting safeguards

- One named server per system, so hooks and permission rules can target `@gitlab`, `@teradata`, `@sqlserver`.
- Read-only database accounts are the real control. Hooks and steering are a second layer.
- Do not put `"autoApprove": ["*"]` on any of these servers.
- Add PreToolUse hooks that block SQL containing write or DDL keywords for query tools (see `.kiro/hooks` in this repo once added).
- Set `chmod 600` on `mcp.json` files and list the environment variables in the IDE "Mcp Approved Env Vars" setting.
- Never paste credentials into chat, steering or skills.
- Disclose tools in tiers. Enable only the servers an agent needs, scope its `tools` to `@<server>`, and load detail through skills on demand. Many enabled servers cost context on every turn (see [agent-harness-context-engineering.md](agent-harness-context-engineering.md)).
- Bound output size: `TOP` or `SAMPLE` for SQL, `per_page` for GitLab lists, line ranges for files. Prefer aggregates, and write large results to a notes file and cite it.
- Keep database MCP access read-only, and also scan SQL files that agents run from a shell, because a shell bypasses MCP tool matchers.

## Sources

- [GitLab MCP server documentation](https://docs.gitlab.com/user/gitlab_duo/model_context_protocol/mcp_server/)
- [Teradata MCP server README](https://raw.githubusercontent.com/Teradata/teradata-mcp-server/main/README.md)
- [Teradata MCP server installation guide](https://github.com/Teradata/teradata-mcp-server/blob/main/docs/server_guide/INSTALLATION.md)
- [Teradata MCP server security guide](https://raw.githubusercontent.com/Teradata/teradata-mcp-server/main/docs/server_guide/SECURITY.md)
- [SQL MCP Server overview (Data API builder)](https://learn.microsoft.com/en-us/azure/data-api-builder/mcp/overview)
- [Azure-Samples/SQL-AI-samples](https://github.com/Azure-Samples/SQL-AI-samples)
- [Kiro MCP configuration](https://kiro.dev/docs/mcp/configuration/)
- [Kiro MCP security best practices](https://kiro.dev/docs/mcp/security/)
- Repository reference sources: `Jev-Engineering-for-Coding-Agents.pdf`, `Thoughts_on_a_TypeSafe_Coding_Agent.pdf`
