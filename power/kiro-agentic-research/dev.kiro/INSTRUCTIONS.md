# Kiro Agentic Research

Workflows and rules for working with GitLab, Teradata and SQL Server through MCP while keeping token cost and context small.

## What it covers

- Skills: `gitlab-mr-review`, `teradata-query-optimization`, `sqlserver-query-tuning`, `mcp-server-onboarding`.
- Steering in `dev.kiro/steering/`: context hygiene, MCP usage, security, SQL gotchas, GitLab gotchas.
- An MCP server entry `bounded` (disabled) that launches `kiro-mcp-proxy`, which caps rows, `per_page` and characters of tool results.

## Setup

1. Write a proxy config as a JSON file with `upstreams` (each with `command`, `args`, `env`, and optional `allow_tools` and `deny_tools`) and a `policy` object (`max_rows`, `max_chars`, `max_per_page`, `redact_patterns`). A full sample is `proxy/proxy.example.json` at https://github.com/JaredVogler2/Agentic_research. Set `KIRO_MCP_PROXY_CONFIG` to the absolute path of your file.
2. Set the environment variables the config references and add their names to the Kiro setting `Mcp Approved Env Vars`.
3. Enable the `bounded` server only after the upstreams are configured. Sign in per account where a server needs OAuth.

## Not included

Hooks and custom agents are not part of this power. The guard hooks rely on native Kiro exit-code blocking, which Agent Plugins hook handlers do not use. Install hooks and agents with `installers/install.sh` or `installers/install.ps1` from the repository.

Steering files here carry no inclusion front matter, because the power steering format does not document inclusion modes. The agent reads the file it needs.
