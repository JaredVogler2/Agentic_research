# Agent implementation guide

Audience: a Kiro agent (IDE or CLI) on another machine or account that must understand this repository and adopt it into its own configuration. Every claim below points at a file in this repository. Kiro behavior comes from the docs, not from a live Kiro run (see [Verified versus unverified](#verified-versus-unverified)). Nothing here contains a secret, and no cost or token numbers have been measured.

## Index

1. [Overview](#overview)
2. [Quick-start decision flow](#quick-start-decision-flow)
3. [Components](#components)
   - [Steering](#1-steering)
   - [Hooks](#2-hooks)
   - [Custom agents](#3-custom-agents)
   - [Skills](#4-skills)
   - [MCP config](#5-mcp-config)
   - [Bounding proxy](#6-bounding-proxy)
   - [Installers](#7-installers)
   - [Power](#8-power)
   - [Notes directory](#9-notes-directory)
   - [Benchmark and measurement plan](#10-benchmark-and-measurement-plan)
4. [Adaptation checklist](#adaptation-checklist)
5. [Verified versus unverified](#verified-versus-unverified)
6. [Troubleshooting](#troubleshooting)
7. [Related documents](#related-documents)

## Overview

The repository is a read-only-first Kiro setup for GitLab, Teradata and SQL Server reached through MCP servers. Design rules, in order of strength:

1. Real controls are database accounts with read-only rights and narrow GitLab tokens (`.kiro/steering/security.md`). Everything else is a second layer.
2. Hooks block write SQL and secret access before a tool runs (`.kiro/hooks/`).
3. Custom agents restrict tools per role (`.kiro/agents/`).
4. Steering and skills tell the model how to behave and keep context small (`.kiro/steering/`, `.kiro/skills/`).
5. An optional proxy caps how much data an MCP tool can return (`proxy/kiro_mcp_proxy.py`).

| Component | Source of truth | Installed to (user scope) | Needs adapting for |
|---|---|---|---|
| Steering | `.kiro/steering/*.md` | `~/.kiro/steering/` | Your servers, dialects, GitLab workflow |
| Hooks | `.kiro/hooks/*.json`, `.kiro/hooks/scripts/*.py` | `~/.kiro/hooks/` | Server names in matchers, Python launcher |
| Agents | `.kiro/agents/*.json` | `~/.kiro/agents/` | Server names, tool-name patterns |
| Skills | `.kiro/skills/<name>/SKILL.md` | `~/.kiro/skills/` | Rarely; check tool names mentioned |
| MCP config | `.kiro/settings/mcp.json` | merged into `~/.kiro/settings/mcp.json` (opt-in) | GitLab host, server commands, env var names |
| Proxy | `proxy/` | `~/.kiro/tools/kiro-mcp-proxy/` | Upstreams and limits in your own `proxy.json` |
| Installers | `installers/` | not installed | Nothing |
| Power | `power/kiro-agentic-research/` (generated) | imported through Kiro | Regenerate after edits |
| Notes | `docs/notes/` | per project | Nothing |
| Benchmark | `benchmark/`, `docs/measurement-plan.md` | not installed | Prompts, if you change tasks |

The installer skips files that describe this repository itself: `steering/product.md`, `steering/structure.md`, `steering/tech.md`, `hooks/docs-sync.json` (`REPO_SPECIFIC` in `installers/install.py`). Write your own `product`, `structure` and `tech` steering for each project.

## Quick-start decision flow

Answer in order and stop at the first match.

1. **Do you only want skills and steering rules, in the IDE or CLI V3, and no guards?** Import the Power ([section 8](#8-power)). Note the pinned tag problem there.
2. **Are you using the Kiro CLI and want everything for all projects?** Run the installer in user scope:
   ```
   bash installers/install.sh --dry-run
   bash installers/install.sh --yes
   ```
   Global hooks are documented for CLI V3 only (`docs/research/kiro-config-locations.md`).
3. **Are you using the Kiro IDE?** Install per project, because IDE global hooks are not documented:
   ```
   bash installers/install.sh --scope workspace --target /path/to/project --dry-run
   bash installers/install.sh --scope workspace --target /path/to/project --yes
   ```
   Agents with relative `file://` resources are also safest in workspace scope.
4. **Windows?** Use `installers\install.ps1` with the same flags. It was never run (see [Verified versus unverified](#verified-versus-unverified)), so always start with `--dry-run`, or call `python installers\install.py` directly.
5. **Need MCP servers?** Add `--components mcp` (merged, servers stay disabled), then follow [MCP config](#5-mcp-config). The default components are `steering,hooks,agents,skills,proxy`; `mcp` is never default (`DEFAULT_COMPONENTS` in `installers/install.py`).
6. **Your own steering conflicts with the repository's?** Do not run the installer blindly. Copy only the files you want, or run `--components` with a subset such as `hooks,skills`.
7. **Enforcing steering for a team?** Push `~/.kiro/steering` with MDM, Group Policy or a central repository, as `docs/distribution.md` describes.

Then, on every machine regardless of route: set the environment variables, add their names to `Mcp Approved Env Vars` (IDE), edit the GitLab host, set `"disabled": false` on servers you use, open the project and trust the workspace.

## Components

### 1. Steering

**Purpose.** Always-on rules and file-triggered rules that keep the agent read-only, bounded and token-frugal.

**Files** (`.kiro/steering/`):

| File | Inclusion (front matter) | Content | Portable? |
|---|---|---|---|
| `context-hygiene.md` | `always` | Search first, read ranges, keep durable state in `docs/notes/current-state.md` | Yes |
| `mcp-usage.md` | `always` | Read-only default, confirm before writes, explore schema first, bound results, tiered tool disclosure, prefer the `bounded` server when enabled | Yes, edit server names |
| `security.md` | `always` | No secrets in files, read-only accounts, no `autoApprove: *`, data sensitivity table | Yes, edit the sensitivity table to your policy |
| `sql-conventions.md` | `fileMatch` `**/*.sql` | Dialect first, bounded SELECT, join and predicate rules | Yes |
| `sql-gotchas.md` | `fileMatch` `**/*.sql` | A list you extend each time a query goes wrong | Starts nearly empty, keep your own |
| `gitlab-gotchas.md` | `fileMatch` `**/.gitlab-ci.yml`, `**/.gitlab/**` | Same, for GitLab | Keep your own |
| `gitlab-workflow.md` | `auto` with `name` and `description` | MR, issue and pipeline rules, loaded when the request mentions GitLab | Yes |
| `product.md`, `structure.md`, `tech.md` | `always` | Describe this repository | No, not installed |

**How it works.** Kiro reads front matter `inclusion`: `always`, `fileMatch` (with `fileMatchPattern`), `manual` or `auto` (needs `name` and `description`). Workspace steering wins over `~/.kiro/steering` on conflict. Always-included files warn at 40,000 characters each or 100,000 total (`docs/research/kiro-config-locations.md`). `python3 benchmark/audit_context.py --path .` counts them.

**Adapt.**
- Change server names in `mcp-usage.md` (`gitlab`, `teradata`, `sqlserver`, `bounded`) to yours.
- Replace the sensitivity table in `security.md` with your data classification and approved providers.
- Change `fileMatchPattern` if your SQL or CI files use other extensions or paths.
- Keep always-included files short. Move anything situational to `fileMatch` or `auto`.
- Do not copy the `power/` steering files into `.kiro/steering/`: they have no front matter, so they would not carry inclusion modes.

**Verify.** `python3 benchmark/audit_context.py --path <dir>` for size. In Kiro, ask a question the rule answers and check behavior. Custom agents need `file://.kiro/steering/**/*.md` in `resources` to get steering, though the CLI inherits default steering unless `chat.disableInheritingDefaultResources` is true.

**Careful.** An always-on rule costs tokens on every request. Do not paste secrets or real data into steering.

### 2. Hooks

**Purpose.** Deterministic guards and automation. Format: `.kiro/hooks/*.json`, `"version": "v1"`, PascalCase triggers. The older `.kiro.hook` extension is not used.

**Files.**

| Hook file | Trigger and matcher | Action | Effect |
|---|---|---|---|
| `sql-write-guard.json` | `PreToolUse` on `@teradata`, `@sqlserver`, `@bounded`, `shell` | `python3 .kiro/hooks/scripts/sql_guard.py` | Exit 2 (block) if write or DDL SQL appears in tool input or in a SQL file run through a database client shell command |
| `secret-guard.json` | `PreToolUse` on `write`, `read`, `shell` | `python3 .kiro/hooks/scripts/secret_guard.py` | Exit 2 if content looks like a credential, or a path or command names `.env*` (not `.env.example`) or `~/.ssh` |
| `validate-on-save.json` | `PostFileSave` matching `\.(json|md)$` | `validate_config.py` | Reports invalid JSON, bad front matter, em dashes |
| `sql-review-on-save.json` | `PostFileSave` matching `\.sql$` | agent prompt | Reviews SQL against `sql-conventions` |
| `context-reload.json` | `SessionStart`, `PostCompact` | `print_notes.py` | Prints `docs/notes/current-state.md` into context |
| `post-change-review.json` | `Manual` | agent prompt | Review prompt for `reviewer`. CLI V3 lists Manual without an invoke action. IDE supports only legacy Manual hooks |
| `docs-sync.json` | `PostFileSave` on `.kiro/...` | agent prompt | Keeps README in step. Repository-specific, not installed |

**How the guards work.**
- `sql_guard.py` reads the hook event JSON from stdin. For non-shell tools it scans every string in `tool_input` after stripping comments and string literals, and blocks on `INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|EXEC|EXECUTE|CALL|REPLACE|RENAME|COLLECT STATISTICS|BT|ET`. For shell it only acts when the command names a database client (`sqlcmd`, `osql`, `bteq`, `tdsql`, `bcp`, `mssql-cli`, `usql`, `isql`, `invoke-sqlcmd`), then scans the command and any `.sql` file it names (up to 1,000,000 bytes). Unreadable or oversized scripts are blocked.
- `secret_guard.py` checks path keys (`path`, `file_path`, `filePath`, `file`, `paths`, `files`, `target`) and the shell `command` for `.env` and `.ssh`, then scans all strings against token patterns (GitLab `glpat-`, AWS `AKIA`, private keys, connection-string passwords, URIs with passwords, long bearer tokens). A `${VAR}` reference is allowed.
- Both exit 0 on malformed input and 2 on a block. Per the [hook actions docs](https://kiro.dev/docs/hooks/actions/), CLI V3 blocks PreToolUse on exit 2. Other nonzero exits warn and proceed on CLI. IDE blocks on any nonzero exit.
- Both are stdlib-only Python. Tests: `tests/test_hook_scripts.py`.

**Configuration and adaptation.**
- `matcher` uses `@server` selectors (`@teradata`, `@sqlserver`) or categories (`read`, `write`, `shell`). Rename the `@server` to match your server name in `mcp.json`. If you route through the proxy, the model sees `mcp_bounded_<upstream>__<tool>` (`proxy/README.md`), so the SQL guard includes `@bounded`. It skips the example GitLab upstream (`gitlab__*`) and scans nested describe calls. Adapt this exception if you rename an upstream. The guard is a heuristic. Keep database credentials read-only.
- Prefer `@server` selectors over hand-written `mcp_*` globs, which can over-match (`docs/research/kiro-verification-log.md`).
- `BLOCKED` in `sql_guard.py` and `PATTERNS` in `secret_guard.py` are the lists to extend for your dialects and token formats.
- The `command` string starts with `python3`. The installer rewrites it to the detected launcher, and for user scope to the absolute installed script path (`HOOK_CMD_RE` and `render_hook` in `installers/install.py`). When copying by hand, set the launcher yourself (`python` or `py -3` on Windows) and use an absolute path if the hook lives in `~/.kiro/hooks`.

**Verify.**
```
python3 -m pytest -q tests/test_hook_scripts.py
echo '{"tool_input":{"query":"DROP TABLE t"}}' | python3 .kiro/hooks/scripts/sql_guard.py; echo "exit=$?"
```
Expect `exit=2` and a message on stderr. Then trigger the hook inside Kiro to confirm the event shape matches: the scripts assume a `tool_input` object, which came from the hook docs, not from a live run.

**Careful.**
- A regex guard is a second layer. It can false-positive on keywords such as `CALL`, `REPLACE`, `BT` or `ET` used as whole words in a read-only statement, and it can miss obfuscated SQL. The database account permissions are the real control.
- `.env` blocking checks path-like keys and the shell command, not file content, so documentation that mentions `.env` is allowed.
- Hooks run only in a trusted workspace.
- The Power cannot carry these hooks. Plugin hook handlers do not use native exit-code blocking (`installers/build_power.py` docstring).

### 3. Custom agents

**Purpose.** One role per agent, with the smallest tool list and explicit permission rules.

**Files** (`.kiro/agents/`):

| Agent | Tools | MCP access | Writes |
|---|---|---|---|
| `gitlab-agent` | `read`, `@gitlab` | allow `gitlab/get_*`, `list_*`, `search*`; deny `create_*`, `update_*`, `delete_*`, `merge_*`, `manage_*` | denied (`fs_write`, `shell`) |
| `teradata-analyst` | `read`, `@teradata` | allow `teradata/base_readQuery`, `base_tableList`, `base_databaseList`, `base_tablePreview`, `base_columnDescription`, `base_tableDDL`; deny `bar_*`, `sec_*`, `dba_*` | `fs_write` ask for `**/*.sql`, `docs/**`; shell denied |
| `sqlserver-analyst` | `read`, `@sqlserver` | allow `sqlserver/describe_*`, `read_*`, `list_*`; deny `create_*`, `update_*`, `delete_*`, `execute_*`, `drop_*` | same as Teradata |
| `reviewer` | `read` | no MCP (`includeMcpJson: false`, deny `**`) | denied |

**How it works.** Each file is JSON with `name`, `description`, `prompt`, `tools`, `includeMcpJson`, `resources`, `permissions.rules` and `welcomeMessage`. Rules use `capability` (`mcp`, `fs_read`, `fs_write`, `shell`), `match` globs, optional `exclude`, and `effect` (`allow`, `ask`, `deny`). All analyst agents exclude `.env*` and `**/.ssh/**` from `fs_read`. Prompts end with a 15-line summary limit so subagent output does not flood the parent context. Schema reference: [custom agent reference](https://kiro.dev/docs/custom-agents/configuration-reference/). This repository uses `tools` and `permissions.rules`, not `allowedTools` (`.kiro/steering/tech.md`).

**Adapt.**
- Replace the server segment in `tools` (`@gitlab`) and in each `match` (`gitlab/get_*`) with your server name. If you use the proxy, the names become `bounded/<upstream>__<tool>`.
- Replace the tool-name patterns with the real tool names your server exposes. The Teradata names (`base_readQuery`, ...) and SQL Server names (`describe_*`, `read_*`) were taken from the research (`docs/research/mcp-gitlab-teradata-sqlserver.md`), not from a live server. List your server's tools first and match exactly.
- If your Teradata profile is not `dataScientist`, re-check which tools it exposes.
- Edit the `resources` globs if your steering or skill paths differ.

**Verify.** Open the agent in Kiro, ask it to perform a denied action (for example create an issue with `gitlab-agent`), and confirm refusal. Confirm that a tool name you allowed actually exists on the server.

**Careful.** Whether `file://` resources resolve from `~/.kiro/agents` is unverified, so prefer workspace scope for agents. In the CLI, custom agents inherit default steering, skills and AGENTS.md unless `kiro-cli settings chat.disableInheritingDefaultResources true`.

### 4. Skills

**Purpose.** Repeatable workflows loaded on demand, instead of long always-on rules.

**Files** (`.kiro/skills/<name>/SKILL.md`; each has front matter `name` and `description`, and Kiro matches on the description):

| Skill | Use when the user asks about |
|---|---|
| `gitlab-mr-review` | Reviewing a merge request, its diff, pipeline status |
| `teradata-query-optimization` | Teradata EXPLAIN, spool, product joins, primary index, statistics |
| `sqlserver-query-tuning` | Execution plans, missing indexes, parameter sniffing, scans, statistics |
| `mcp-server-onboarding` | Adding or auditing an MCP server entry |

**Adapt.** Keep `name` equal to the folder name. Rewrite the `description` triggers in your team's vocabulary, since the description decides when the skill loads. Check that tool names mentioned in the body match your servers. Keep each skill short.

**Verify.** `python3 .kiro/hooks/scripts/validate_config.py .kiro/skills/*/SKILL.md` checks front matter (full YAML check needs `pyyaml`; without it the check is skipped for Markdown). Then ask a matching question in Kiro and see whether the skill is used.

**Careful.** Workspace skills win over global. The CLI 3.7.1+ also reads `.agents/skills/` and `~/.agents/skills/`.

### 5. MCP config

**Purpose.** Declare servers, disabled by default, with secrets only as `${ENV_VAR}` references.

**File.** `.kiro/settings/mcp.json` defines four servers:

| Server | Transport | Notes |
|---|---|---|
| `gitlab` | HTTPS `url` `https://gitlab.example.com/api/v4/mcp` | Header `X-Gitlab-Mcp-Server-Read-Only: true`; toolsets `core,merge_requests,work_items,repository,ci` |
| `gitlab-write` | same URL | Prefix header `X-Gitlab-Mcp-Server-Tool-Name-Prefix: gl_w`; no read-only header. Keep disabled unless writes are needed |
| `teradata` | `uvx teradata-mcp-server --profile dataScientist` | `DATABASE_URI` from `${TERADATA_DATABASE_URI}` |
| `sqlserver` | `dab start --mcp-stdio role:reader --config dab-config.json` | `MSSQL_CONNECTION_STRING` from `${MSSQL_CONNECTION_STRING}`. `dab-config.json` is local and git-ignored |

All have `"disabled": true` and `"autoApprove": []`. Variable names are listed in `.env.example`. `.kiro/settings/mcp.proxy.example.json` shows the `bounded` entry that launches the proxy.

**Adapt.**
- Replace `gitlab.example.com` with your host. Kiro does not document `${VAR}` inside `url`, so edit it by hand.
- Rename servers freely, but then update every hook matcher, agent `tools` and `match`, and steering mention (see [Adaptation checklist](#adaptation-checklist)).
- Change env var names if your environment already uses others. The names appear in `mcp.json`, `.env.example`, `proxy/proxy.example.json` and the Power's `mcp.json`.
- GitLab authentication for the direct HTTP entries is OAuth with a browser sign-in on first connection, or a fine-grained personal access token (`docs/research/mcp-gitlab-teradata-sqlserver.md`). The proxy needs a personal access token instead (`proxy/README.md`).
- Declare each server in one file only. The same server in workspace and user files signs in twice.
- Remote URLs must be HTTPS (HTTP only for localhost).

**Verify.** Set `"disabled": false`, restart or reload MCP in Kiro, and check the server lists its tools. Run `python3 .kiro/hooks/scripts/validate_config.py .kiro/settings/mcp.json` for JSON validity. Installing with `--components mcp` merges missing servers as disabled and keeps yours.

**Careful.**
- `${VAR}` in `env` and `headers` expands only for names in the IDE setting `Mcp Approved Env Vars`. Add names, never values, on each machine.
- Never set `autoApprove` to `*`.
- If you enable the proxy, disable the direct servers it wraps so the model does not see both.

### 6. Bounding proxy

**Purpose.** Cap what an MCP tool can pour into context. Reading and searching dominate token use, per the harness note (`docs/research/agent-harness-context-engineering.md`). That is a claim from the reference PDFs. The effect in Kiro has not been measured.

**Files.** `proxy/kiro_mcp_proxy.py` (single script, stdlib only, Python 3.8+), `proxy/proxy.example.json`, `proxy/README.md`, `proxy/pyproject.toml` (script `kiro-mcp-proxy`, version 0.1.0), tests in `tests/proxy/` (`test_proxy.py`, `fake_upstream.py`).

**How it works.** It is a stdio MCP server that starts or calls the upstreams listed in its config and exposes `<upstream>__<tool>`. Only `tools/*`, `ping` and `initialize` are proxied; resources, prompts and upstream sampling or roots requests are not. Logs go to stderr, stdout carries JSON-RPC only.

Config keys (all in `proxy/README.md`, defaults in `kiro_mcp_proxy.py`):

| Area | Keys |
|---|---|
| Upstreams | `upstreams.<name>` with `command`, `args`, `env` (stdio) or `url`, `headers` (HTTP, static headers only), plus `allow_tools`, `deny_tools` (deny wins) |
| Row and size caps | `policy.max_rows`, `max_per_page`, `max_chars`, `row_keys`, `clamp_args`, `truncation_marker` |
| Spill | `policy.spill_dir` (private 0600 files, refused if not private to the user) |
| Schema-first | `policy.describe_tools`, `describe_allow_tools` |
| Safety | `policy.redact_patterns`, `max_description_chars`, `request_timeout_s` |
| Overrides | `policy.tool_overrides` (can set per-tool `schema_only`) keyed by glob on `<upstream>__<tool>` or the bare tool name |

Example values in `proxy.example.json`: `max_chars` 20000, `max_rows` 20, `max_per_page` 20, `max_description_chars` 160, `request_timeout_s` 60. These are example limits, not tuned or measured.

`${VAR}` in any config string is expanded from the environment at startup. A missing variable becomes an empty string with a stderr warning. `--stats-file <path>` appends one JSON line per call (`tool`, `raw_chars`, `returned_chars`, `truncated`, and a chars/4 estimate that is not a tokenizer count).

**Run.**
```
python3 proxy/kiro_mcp_proxy.py --config /absolute/path/proxy.json
```
The config path can also come from `KIRO_MCP_PROXY_CONFIG`.

**Adapt.**
1. Copy `proxy/proxy.example.json` (the installer places it at `~/.kiro/tools/kiro-mcp-proxy/proxy.example.json`) to your own `proxy.json` outside version control if it holds environment-specific values.
2. Edit `upstreams`: GitLab host, token env var name, `deny_tools` globs for your server's write tools, Teradata and SQL Server commands.
3. Tune `policy` limits and `redact_patterns` to your data.
4. Copy `.kiro/settings/mcp.proxy.example.json` into your `mcp.json`, replace both `/ABSOLUTE/PATH/...` placeholders with real absolute paths, and set `disabled` to `false`. Use `python` or `py` on Windows if `python3` is missing. `${HOME}` in `args` is not documented, so use absolute paths.
5. Disable the direct `gitlab`, `teradata` and `sqlserver` entries.
6. Update hook matchers and agent patterns to `bounded` names (see components 2 and 3).

**Verify.**
```
python3 -m pytest -q tests/proxy
```
Then connect the proxy in Kiro, call `describe_<upstream>` and a list tool, and confirm the footer or truncation marker appears for large results. Use `--stats-file` to compare `raw_chars` and `returned_chars`.

**Careful.**
- `describe_<upstream>` refuses any tool whose upstream annotations lack `readOnlyHint: true` (or that has `destructiveHint`), unless the tool name matches `policy.describe_allow_tools`. If `describe_` returns a refusal for a server that does not set annotations, either add specific patterns to `describe_allow_tools` or call the tool directly. For an upstream you do not trust, set `describe_tools` to `false`. Do not auto-approve `describe_*` for upstreams whose annotations you have not checked.
- HTTP upstreams that need OAuth are not supported. Use a personal access token with the narrowest scopes.
- The proxy cannot see Kiro's token accounting.
- Redaction is regex based and can miss formats you did not list.

### 7. Installers

**Purpose.** Copy the `.kiro/` content into `~/.kiro` or a project, idempotently and without losing local edits.

**Files.** `installers/install.py` (all logic), `install.sh` (finds `python3` or `python`, runs `install.py`), `install.ps1` (finds `py -3`, `python`, `python3`), `sync.sh` and `sync.ps1` (run the installer with `--update --yes`), `build_power.py`. Tests: `tests/installers/test_installer.py`.

**Flags** (`install.py` `parse_args`, also in `docs/distribution.md`): `--scope user|workspace`, `--target DIR`, `--components` from `steering,hooks,agents,skills,mcp,proxy`, `--dry-run`, `--uninstall`, `--force`, `--yes`, `--update`, `--python CMD`, `--verbose`.

**Behavior** (from `docs/distribution.md`, covered by the installer tests):
- Compares files by sha256. A rerun changes nothing and makes no backups.
- Backs up a differing destination to `<file>.bak-<timestamp>` before replacing it.
- Records installed files and hashes in `~/.kiro/.agentic-research-manifest.json`. Uninstall removes only unmodified listed files, and `--force` also removes modified ones after backing them up.
- `mcp` merge adds missing servers disabled, keeps existing servers and keys, backs up first, and stops without change on invalid JSON.
- Never reads or copies `.env` files.

**Adapt.** If your Kiro config home is not `~/.kiro` (unverified for Windows, see `docs/research/kiro-config-locations.md`), use `--scope workspace`. If your Python launcher differs, pass `--python`. To ship your own variant, edit `.kiro/` in a fork and run `python3 installers/build_power.py`.

**Verify.** `--dry-run` first, then inspect `~/.kiro` and the manifest. Run `python3 -m pytest -q tests/installers`.

**Careful.** `--update` runs `git pull --ff-only` in the clone and was never run. User scope writes into your global Kiro config, and it can sit beside your existing steering and agents. Review the dry run for name collisions: a file with the same name that differs from the installed version is backed up and replaced.

### 8. Power

**Purpose.** A lighter route that carries skills, steering and a disabled proxy MCP entry.

**Files.** `power/kiro-agentic-research/`: `plugin.json`, `mcp.json`, `dev.kiro/INSTRUCTIONS.md`, `dev.kiro/steering/` (`context-hygiene`, `mcp-usage`, `security`, `sql-gotchas`, `gitlab-gotchas`), `skills/` (the four skills). Generated by `installers/build_power.py` from `.kiro/`. Run `python3 installers/build_power.py --check` to detect drift (a test also fails on drift).

**Import.** Powers panel, Add Custom Power, then the folder or the GitHub URL ([Create powers](https://kiro.dev/docs/powers/create/)).

**Known gap.** `power/kiro-agentic-research/mcp.json` runs the proxy with `uvx --from git+https://github.com/JaredVogler2/Agentic_research@v0.1.0#subdirectory=proxy`. **The tag `v0.1.0` does not exist yet** (`git tag` lists none), so that `uvx` command fails until the maintainer creates and pushes it. Until then, import the Power but leave `bounded` disabled, or run the proxy by the local `python3` route in [section 6](#6-bounding-proxy). The Power's `bounded` entry is also disabled by default (`extensions.dev.kiro.disabled`).

**Adapt.** To point at your fork or another tag, change `VERSION` and the pinned URL in `installers/build_power.py`, regenerate, and commit. Do not edit generated files in `power/` by hand. Set `KIRO_MCP_PROXY_CONFIG` to your proxy config path. Server names in a Power are namespaced `power-<power>-<server>`, so agent and hook patterns for it differ from the direct names.

**Careful.** No hooks and no agents in the Power. An untrusted workspace does not load plugins that contain hooks. Where Kiro stores imported powers is unverified.

### 9. Notes directory

**Purpose.** Durable state outside the chat. `docs/notes/README.md` says to keep `current-state.md` short (goal, plan, decisions, open questions, started subgoals), put large outputs in `<topic>.md` as aggregates or masked samples, and keep out secrets and row-level personal data.

**How it connects.** `context-reload.json` runs `print_notes.py` at `SessionStart` and `PostCompact`. It prints `docs/notes/current-state.md` relative to the working directory, so it works only where that file exists. `context-hygiene.md` tells the agent to use it. The proxy spill files hold full tool output outside the context, and agents read them in ranges.

**Adapt.** Keep the same path in all three places (`print_notes.py`, `context-hygiene.md`, `docs/notes/README.md`) if you move it.

### 10. Benchmark and measurement plan

**Purpose.** Compare four setups (A baseline, B steering plus agent, C plus proxy, D plus skills and hooks) on the same two tasks.

**Files.** `docs/measurement-plan.md`, `benchmark/prompts/gitlab-mr-review.md`, `benchmark/prompts/sql-read-task.md`, `benchmark/rubric.md`, `benchmark/results.template.csv`, `benchmark/summarize.py` (medians and ranges, never fills missing cells), `benchmark/audit_context.py` (static character counts, chars/4 estimate), `tests/test_benchmark.py`.

**Status.** No credits, tokens or live Kiro quality scores have been measured. All result cells in `docs/measurement-plan.md` read "to be measured". Treat claims like "the proxy lowers credits" as hypotheses.

**Offline evidence-budget experiment.** `benchmark/evidence_budget.py` adds a canonical harness manifest, semantic configuration checks, evidence contracts, deterministic progressive-disclosure fixtures, and hash-linked receipts. Its generated report is `docs/research/evidence-budgeted-findings.md`, with the method and limitations in `docs/research/evidence-budgeted-progressive-disclosure.md`. Those results measure synthetic serialized characters and evidence preservation, not Kiro tokens, credits, or live task quality.

**Adapt.** Choose your own MR and database for the prompts, record your Kiro version, surface and model per run, use at least 3 runs per variant and 5 or more to compare. Read credits with `/usage` in the CLI. The IDE credit display location was not found.

## Adaptation checklist

Work top to bottom. Tick each item on your machine.

- [ ] Decide scope: user (CLI) or workspace (IDE and team repos), using the decision flow above.
- [ ] Run the installer with `--dry-run` and review the planned files, especially collisions with your existing steering, agents and skills.
- [ ] **Server names.** List the names in your `mcp.json`. Where they differ from `gitlab`, `gitlab-write`, `teradata`, `sqlserver`, `bounded`, update:
  - hook matchers `@teradata` and `@sqlserver` in `.kiro/hooks/sql-write-guard.json`
  - agent `tools` (`@gitlab`, `@teradata`, `@sqlserver`) and every `permissions.rules` `mcp` match in `.kiro/agents/*.json`
  - server names in `.kiro/steering/mcp-usage.md` and the skills
  - `gitlab-agent` prompt text ("Use only the gitlab MCP server")
- [ ] **Tool-name patterns.** Run your servers, list their real tool names, and fix the allow and deny globs in the agents, `deny_tools` in `proxy.json`, and `describe_allow_tools` if needed. Do not trust the example names.
- [ ] **Proxy naming.** If you use the proxy, tools are `<upstream>__<tool>` under the server `bounded`. Check the `@bounded` SQL guard matcher and change agent patterns accordingly.
- [ ] **Paths.** Absolute paths for the proxy script and config in `mcp.json`. Absolute script paths for hooks in `~/.kiro/hooks` (the installer does this). `dab-config.json` location. `docs/notes/current-state.md` path.
- [ ] **Env var names.** Keep names consistent across `.env.example`, `.kiro/settings/mcp.json`, `proxy.json`, and the Power `mcp.json`. Set values in the OS environment only. Add the names to `Mcp Approved Env Vars` (IDE). Restart Kiro after setting them (`setx` on Windows needs a restart).
- [ ] **GitLab host.** Replace `gitlab.example.com` in `.kiro/settings/mcp.json` and `proxy.json`.
- [ ] **Python launcher.** `python3`, `python` or `py -3`. Pass `--python` to the installer or edit hook commands.
- [ ] **Credentials.** Read-only database users (`SELECT` on Teradata, `db_datareader` on SQL Server), narrow GitLab token scopes. These are the real controls.
- [ ] **Steering and policy.** Replace the data sensitivity table in `security.md` and your approved providers. Write project `product`, `structure` and `tech` steering.
- [ ] **Dialect lists.** Extend `BLOCKED` in `sql_guard.py` and `PATTERNS` in `secret_guard.py` if your environment needs more.
- [ ] **Verify.** `python3 -m pytest -q` (61 passed, 1 skipped on the last run in this repository; the skip is the PowerShell test when `pwsh` is absent), then the behavior checks in each component section.
- [ ] **Trust the workspace** in Kiro so steering, agents, hooks and MCP load.
- [ ] **Record deviations** in your own `docs/notes/` so the next agent knows what differs from this repository.

## Verified versus unverified

"Confirmed" means stated in the Kiro docs on 2026-12-12 per `docs/research/kiro-verification-log.md`. No Kiro IDE or CLI was run, so nothing below was observed in a live Kiro.

| Item | Status | Source |
|---|---|---|
| Non-zero exit from a PreToolUse command hook blocks the tool and sends stderr to the agent | Confirmed in docs. Script exit codes covered by `tests/test_hook_scripts.py` | [Hook actions](https://kiro.dev/docs/hooks/actions/) |
| Matcher selectors `@server`, `@server/tool`, categories `read`, `write`, `shell` | Confirmed in docs | [Hook types](https://kiro.dev/docs/hooks/types/) |
| `PostCompact` supports a command action (stdin `summary`, `summary_path`), not an agent action | Confirmed, config corrected | Hook types |
| `${VAR}` in MCP `env` and `headers` expands only for names in `Mcp Approved Env Vars` | Confirmed with condition | [MCP configuration](https://kiro.dev/docs/mcp/configuration/) |
| `${VAR}` in MCP `url` | **Unverified** | GitLab host stays a placeholder |
| Global `~/.kiro/hooks` in the IDE | **Unverified** (documented for CLI V3 only) | Use workspace hooks for the IDE |
| Relative hook command paths from `~/.kiro/hooks` | **Unverified** | Installer writes absolute paths |
| Windows `python3` versus `python` or `py` | **Unverified**, machine specific | Installer detects, `--python` overrides |
| `kiro-cli` reading `~/.kiro/agents` with relative `file://` resources | **Unverified** | Prefer workspace scope for agents |
| Windows `~/.kiro` as `%USERPROFILE%\.kiro` | **Unverified** | `docs/research/kiro-config-locations.md` |
| Credit and token cost of the setup | **Not measured** | `docs/measurement-plan.md` |
| Power `mcp.json` pins tag `v0.1.0` | **Tag does not exist yet**, so that `uvx` command fails | `power/kiro-agentic-research/mcp.json` |
| `install.ps1`, `sync.ps1` | **Never run.** No `pwsh` was available. The PowerShell test in `tests/installers/test_installer.py` skips without `pwsh` | `docs/distribution.md` |
| `--update` and `sync.sh` | **Never run** against a real remote | `docs/distribution.md` |
| Windows quoting of hook commands (paths with spaces, `py -3`) | **Untested** | Installer `render_hook` |
| Proxy `describe_<upstream>` | Refuses servers whose tools lack `readOnlyHint` unless `describe_allow_tools` matches | `proxy/README.md`, `proxy/kiro_mcp_proxy.py` |
| Proxy, hook scripts, installer on Linux with fake upstreams | Unit tested with pytest, not against live GitLab, Teradata or SQL Server | `tests/` |
| Real Teradata and SQL Server tool names used in agent rules | From research, **not checked against live servers** | `docs/research/mcp-gitlab-teradata-sqlserver.md` |
| IDE credit display, `/context show` output format | **Not verified** | `docs/measurement-plan.md` |

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| A write SQL statement was not blocked | The hook matcher does not match the server name (renamed server, or calls go through `bounded`). Add `@bounded` or your name. Check the workspace is trusted and the hook file is in `.kiro/hooks/` |
| Hook runs but nothing happens, or `python3: command not found` | Wrong launcher. On Windows try `python` or `py -3`. Reinstall with `--python CMD` |
| Hook cannot find `.kiro/hooks/scripts/...` | Global hook with a relative path. Reinstall in user scope (absolute path is written) or fix the command |
| Hook falsely blocks a read-only query | `BLOCKED` matched a keyword, for example `CALL`, `REPLACE`, `BT`, `ET` as a standalone word. Rewrite the query or narrow the pattern in `sql_guard.py` and add a test |
| `${GITLAB_TOKEN}` or other `${VAR}` arrives empty | Name not in `Mcp Approved Env Vars` (IDE), or Kiro was started before the variable was set. Add the name and restart Kiro. In the proxy, a missing variable also prints a stderr warning |
| MCP server does not appear | Still `"disabled": true`, workspace not trusted, or the JSON is invalid. Validate with `validate_config.py` |
| GitLab asks you to sign in twice | The server is declared in both workspace and user `mcp.json`. Keep one |
| Agent says it has no steering or skills | Custom agent lacks the `resources` entries, or in the CLI `chat.disableInheritingDefaultResources` is true |
| Agent file loads but resources are missing in global scope | Relative `file://` from `~/.kiro/agents` is unverified. Install agents with workspace scope |
| `describe_<upstream>` returns a refusal | The tool lacks `readOnlyHint: true`. Add a pattern to `policy.describe_allow_tools` or call the tool directly |
| Proxy tools missing | Check the upstream command runs by itself, `allow_tools` and `deny_tools` globs, and stderr logs. Deny wins over allow |
| Proxy output cut off | Intended. Read the spill file named in the footer in ranges, or raise limits in `policy` or `tool_overrides` |
| Power proxy fails to start with a git or tag error | Tag `v0.1.0` does not exist. Use the local `python3` route to the script |
| `build_power.py --check` or its test fails | `.kiro/` changed. Run `python3 installers/build_power.py` and commit `power/` |
| Installer says invalid JSON during `mcp` merge | Your `mcp.json` is malformed. Fix it. The merge made no change |
| Always-on steering warning about size | Over 40,000 characters per file or 100,000 total. Run `benchmark/audit_context.py`, move rules to `fileMatch` or `auto` |
| `validate_config.py` reports an em dash | The repository bans em dashes in written content. Replace with a period or comma |

## Related documents

- [README.md](../README.md), layout and adoption steps
- [docs/README.md](README.md), index
- [distribution.md](distribution.md), routes, installer flags, per account setup
- [measurement-plan.md](measurement-plan.md)
- [research/kiro-optimal-usage.md](research/kiro-optimal-usage.md)
- [research/mcp-gitlab-teradata-sqlserver.md](research/mcp-gitlab-teradata-sqlserver.md)
- [research/agent-harness-context-engineering.md](research/agent-harness-context-engineering.md)
- [research/kiro-verification-log.md](research/kiro-verification-log.md)
- [research/kiro-config-locations.md](research/kiro-config-locations.md)
- [notes/README.md](notes/README.md)
- [../proxy/README.md](../proxy/README.md)
