# Agentic_research

Research and ready-to-adopt configuration for using [Kiro](https://kiro.dev) and custom agents with MCP servers for GitLab, Teradata and SQL Server.

## Layout

| Path | Purpose |
|---|---|
| `docs/agent-implementation-guide.md` | Guide for other Kiro agents: what each component does, where it lives, how to adapt, verify and troubleshoot it |
| `docs/README.md` | Index of the research and of the files to adopt |
| `docs/research/kiro-optimal-usage.md` | Steering, hooks, agents, skills, MCP, permissions, specs, powers, with sources |
| `docs/research/mcp-gitlab-teradata-sqlserver.md` | Server options, auth, read-only safeguards, config snippets, with sources |
| `docs/research/agent-harness-context-engineering.md` | Token economics, tool disclosure, durable state, permissions and routing practices from the two PDFs, mapped to Kiro |
| `Jev-Engineering-for-Coding-Agents.pdf`, `Thoughts_on_a_TypeSafe_Coding_Agent.pdf` | Reference sources for the harness and context engineering note |
| `docs/research/kiro-verification-log.md` | Status of each Kiro detail that was unverified, with doc URLs and dates |
| `tests/` | pytest tests for the hook scripts and the proxy (`tests/proxy/`, fake upstream MCP servers) |
| `proxy/` | `kiro-mcp-proxy`: stdlib-only bounding MCP proxy (row, per_page and character caps, spill files, schema-first). See `proxy/README.md` |
| `docs/research/kiro-config-locations.md` | Where Kiro IDE, CLI and Web read user-level and workspace-level config, with sources and unverified items |
| `docs/distribution.md` | Deploying to many machines and accounts, IDE versus CLI, env vars per OS, upgrade and uninstall |
| `installers/` | `install.sh`, `install.ps1` (idempotent, backup, manifest, `--dry-run`, `--uninstall`), `sync.sh`/`sync.ps1`, `build_power.py` |
| `power/kiro-agentic-research/` | Generated Kiro Power: skills, steering, disabled proxy MCP entry. No hooks (use the installer) |
| `docs/measurement-plan.md`, `benchmark/` | Benchmark plan for baseline vs optimized setups (credits, context, quality), prompts, rubric, CSV template, `summarize.py`, `audit_context.py`, and `evidence_budget.py`. The evidence-budget experiment has synthetic results; live Kiro credit and quality results remain unmeasured |
| `docs/research/evidence-budgeted-progressive-disclosure.md` | Research paper and implemented methodology for minimizing disclosed context while preserving required evidence, with canonical harness manifests and hash-linked receipts |
| `docs/research/validation-results/` | Sanitized review package with the offline report, compact summary, reproduction commands, adversarial review checklist and explicit live limitations |
| `benchmark/artifacts/` | Reproducible synthetic experiment output, receipt stream, and Kiro configuration manifest |
| `docs/notes/` | Working state and large outputs for agents (plan, findings), no secrets or row-level data |
| `.kiro/steering/` | product, tech, structure, security, MCP usage, context hygiene (always), SQL conventions and SQL gotchas (`*.sql`), GitLab gotchas (GitLab CI files), GitLab workflow (auto) |
| `.kiro/hooks/` | SQL write guard (MCP and shell), secret and sensitive path guard, validate on save, SQL review, docs sync, context reload, post-change review template (Manual is listed but cannot be run from CLI V3 /hooks), plus `scripts/` |
| `.kiro/agents/` | `gitlab-agent`, `teradata-analyst`, `sqlserver-analyst`, `reviewer` (read-only) |
| `.kiro/skills/` | `gitlab-mr-review`, `teradata-query-optimization`, `sqlserver-query-tuning`, `mcp-server-onboarding` |
| `.kiro/settings/mcp.proxy.example.json` | Example `bounded` server that launches the proxy, disabled |
| `.kiro/settings/mcp.json` | `gitlab`, `gitlab-write`, `teradata`, `sqlserver`, all disabled until configured |
| `.env.example` | Environment variable names (copy to a git-ignored `.env`) |

## How to adopt

1. Read the three research documents.
2. Run `bash installers/install.sh --dry-run`, then `bash installers/install.sh --yes` (Windows: `installers\install.ps1`, untested) to install into `~/.kiro`, or add `--scope workspace --target <project>`. Alternatively import `power/kiro-agentic-research` as a Power (skills and steering only). See [docs/distribution.md](docs/distribution.md). Manual copy of `.kiro/` into a project also works.
3. Edit the GitLab host in `.kiro/settings/mcp.json`, set `"disabled": false` on the servers you use, and export the environment variables the MCP config references. Never put secrets in files.
4. Open the project in Kiro and trust the workspace so steering, agents and MCP config load.

## Notes

- Hook files use the current `.kiro/hooks/*.json` format, not the older `.kiro.hook` extension.
- The two PDF files in the repository root are reference sources for [the harness and context engineering note](docs/research/agent-harness-context-engineering.md). The Jev PDF is an independent synthesis, not affiliated with TypeSafe, and its cost figures are illustrative. Leave them in place.
- The hook scripts block with exit code 2. The [hook actions docs](https://kiro.dev/docs/hooks/actions/) specify that exit 2 blocks PreToolUse on CLI V3. Other nonzero exits may only warn there. IDE blocks on any nonzero exit. See the [verification log](docs/research/kiro-verification-log.md) for what is still unverified.
- Kiro expands `${VAR}` in MCP `env` and `headers` only for variable names listed in the IDE setting `Mcp Approved Env Vars`. `${VAR}` in `url` is not documented, so the GitLab host in `.kiro/settings/mcp.json` stays a literal placeholder (`gitlab.example.com`) that you edit.
- Create `dab-config.json` locally for SQL Server (it is git-ignored). Check the Data API builder flags for your version.
