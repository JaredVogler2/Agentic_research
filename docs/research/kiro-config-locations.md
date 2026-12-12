# Where Kiro reads configuration: user level vs workspace level

Checked against kiro.dev docs on 2026-12-12 (sandbox clock). No Kiro IDE or CLI was available to run, so "documented" means stated in the docs, not observed. Anything not stated is marked **unverified**. `~` is the user home directory.

## Artifact table

| Artifact | Workspace path | User path | IDE | CLI | Web | Precedence and caveats | Source |
|---|---|---|---|---|---|---|---|
| Steering | `.kiro/steering/*.md` | `~/.kiro/steering/*.md` | Yes | Yes (V3: all inclusion modes; V1/V2: partial) | Workspace only. `~/.kiro/steering` is not readable in the cloud sandbox; use Configuration Sync | Workspace wins on conflict. Inclusion modes `always`, `fileMatch`, `manual`, `auto`. Custom agents do not get steering unless `resources` has `file://.kiro/steering/**/*.md`, but in the CLI they inherit default steering, skills and AGENTS.md unless `chat.disableInheritingDefaultResources` is true. Always-included files warn at 40,000 characters each or 100,000 total | [Steering](https://kiro.dev/docs/steering/), [Custom agent reference](https://kiro.dev/docs/custom-agents/configuration-reference/) |
| AGENTS.md | Workspace root and subdirectories | `~/.kiro/steering/AGENTS.md` | Yes | Yes | Yes | No inclusion modes, always included | [Steering](https://kiro.dev/docs/steering/) |
| Hooks | `.kiro/hooks/*.json` (schema v1) | `~/.kiro/hooks/` documented for CLI V3 only | Workspace yes. **Global: unverified** (not documented) | Workspace yes. Global documented for V3 | Not documented | Relative command paths: **unverified** for global hooks, so the installer writes an absolute script path. Non-zero exit blocks PreToolUse and UserPromptSubmit and sends stderr to the agent | [Hooks](https://kiro.dev/docs/hooks/), [Types](https://kiro.dev/docs/hooks/types/), [Actions](https://kiro.dev/docs/hooks/actions/) |
| Custom agents | `.kiro/agents/` | `~/.kiro/agents/` | Documented location | Documented location | Not documented | JSON, or Markdown with YAML front matter. Whether relative `file://` resources resolve from `~/.kiro/agents` is **unverified**. `/upgrade-agent` backs up to `.json.bak` | [Custom agent reference](https://kiro.dev/docs/custom-agents/configuration-reference/) |
| Skills | `.kiro/skills/<name>/SKILL.md` | `~/.kiro/skills/` | Yes | Yes. CLI 3.7.1+ also reads `.agents/skills/` and `~/.agents/skills/` | Not documented | Workspace wins over global. `SKILL.md` needs front matter `name` and `description` | [Skills](https://kiro.dev/docs/skills/) |
| MCP servers | `.kiro/settings/mcp.json` | `~/.kiro/settings/mcp.json` | Yes | Yes | Not documented | Merged, workspace wins. `${VAR}` expands in `env` and `headers` only for names in the setting `Mcp Approved Env Vars`. `${VAR}` in `url` is **unverified**. Remote URLs must be HTTPS (HTTP only for localhost). A server in the workspace file needs its own OAuth sign-in, separate from the same server in the user file | [MCP configuration](https://kiro.dev/docs/mcp/configuration/) |
| Powers | Imported through the Powers panel, stored by Kiro (storage path **unverified**) | Same | Yes (install and create) | Yes, CLI V3 | Install only | Server names are namespaced `power-<power>-<server>`. Hooks in a power need Agent Plugins 1.1 and CLI 3.9.0+, and handlers do not use native exit-code rules, so they cannot replace the guard hooks. In a workspace opened as untrusted, plugins containing hooks do not load | [Powers](https://kiro.dev/docs/powers/), [Create powers](https://kiro.dev/docs/powers/create/) |
| CLI settings | Per workspace via `kiro-cli settings --workspace <key> <value>` | `kiro-cli settings <key> <value>` | n/a | Yes | n/a | File location of the settings store is **unverified** (use the command, do not edit files) | [Custom agent reference](https://kiro.dev/docs/custom-agents/configuration-reference/) |
| IDE settings | Workspace settings | IDE user settings | Yes | n/a | n/a | `Mcp Approved Env Vars` lives here. Per-machine, not synced by the installer | [MCP configuration](https://kiro.dev/docs/mcp/configuration/) |

## Settings and approvals that affect distribution

- `chat.disableInheritingDefaultResources` (boolean, default false). Set with `kiro-cli settings chat.disableInheritingDefaultResources true`, or `kiro-cli settings --workspace ...` for one workspace. When true, custom agents get no default steering, skills or AGENTS.md. Built-in agents always inherit. Source: [Custom agent reference](https://kiro.dev/docs/custom-agents/configuration-reference/).
- Environment variables in MCP config: Kiro expands only approved names. Add each variable name (not value) to `Mcp Approved Env Vars` on every machine. A security popup lists unapproved names. Source: [MCP configuration](https://kiro.dev/docs/mcp/configuration/).
- OAuth: sign-in is per server declaration, so the same server declared in both the workspace file and `~/.kiro/settings/mcp.json` signs in twice. Prefer declaring it once. Source: [MCP configuration](https://kiro.dev/docs/mcp/configuration/).
- Team distribution: the steering docs state that global steering can be pushed to user PCs with MDM or Group Policy, or downloaded from a central repository, into `~/.kiro/steering`. Source: [Steering](https://kiro.dev/docs/steering/).
- Configuration Sync: the steering docs say local steering can be uploaded to cloud configuration (opt-in in IDE and CLI) and then applies to every Web cloud session. Details beyond steering were not checked. Source: [Steering](https://kiro.dev/docs/steering/).

## Config home and Windows paths

- `~/.kiro` is the documented user directory in the steering page. On Windows the home directory is normally `%USERPROFILE%`, so the path would be `%USERPROFILE%\.kiro`. **Unverified:** the docs pages fetched do not state this, and no `KIRO_HOME` style override is documented in the pages checked. The installer uses `os.path.expanduser("~")`, which resolves to `USERPROFILE` on Windows and `HOME` elsewhere.
- Pages tried for CLI settings and config home (`/docs/cli/reference/settings/`, `/docs/cli/chat/configuration/`, `/docs/cli/reference/cli-commands/`, `/docs/cli/settings/`) returned no matching content or 404 on 2026-12-12. Re-check [the CLI docs index](https://kiro.dev/docs/cli/) before relying on them.
- Windows Python launcher: whether `python3` exists on Windows is **unverified** and machine specific. The installer probes `py -3`, `python`, `python3` on Windows and `python3`, `python` elsewhere, runs the candidate to confirm it is Python 3, and writes the result into hook commands. Override with `--python`.

## What the installer does with this

| Artifact | Default install | Notes |
|---|---|---|
| Steering, skills, agents | `~/.kiro/...` | Repo-specific files (`product.md`, `structure.md`, `tech.md`) are skipped |
| Hooks | `~/.kiro/hooks/` with absolute script paths | Works on CLI V3. IDE global hooks unverified, so use `--scope workspace --target <project> --components hooks` for the IDE |
| MCP | Opt-in (`--components mcp`), merged, servers disabled | Existing servers are never replaced |
| Proxy | `~/.kiro/tools/kiro-mcp-proxy/` | Reference it by absolute path in `mcp.json` |
| Power | `power/kiro-agentic-research/` | Import from folder or GitHub URL. No hooks inside |
