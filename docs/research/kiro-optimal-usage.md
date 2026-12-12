# Using Kiro and agents optimally

Research notes based on the official Kiro documentation (fetched for this repo, see Sources). Each section ends with the recommendation this repo applies.

## 1. Steering

- Location: `.kiro/steering/*.md` (workspace) and `~/.kiro/steering/` (global). Workspace wins on conflict. `AGENTS.md` at the workspace root or in subfolders is also loaded and is always included.
- Front matter selects the inclusion mode:

| Mode | Front matter | Use |
|---|---|---|
| always | `inclusion: always` | Short, universal rules |
| fileMatch | `inclusion: fileMatch` + `fileMatchPattern: "**/*.sql"` (string or array) | Rules tied to file types |
| manual | `inclusion: manual` | Pulled in with `#name` or `/name` |
| auto | `inclusion: auto` + `name` + `description` | Loaded when the request matches the description |

- Always-included files cost context on every turn. The IDE warns when one file exceeds 40,000 characters or all always-files together exceed 100,000.
- Live references: `#[[file:path]]`, `#[[file:path:12-28]]`, `#[[folder:dir]]`.
- Custom agents do not get steering automatically. Add `"file://.kiro/steering/**/*.md"` to the agent's `resources`.
- Foundation files are `product.md`, `tech.md`, `structure.md`.

Recommendation: keep one small `always` file for global safety rules (MCP and database safety), use `fileMatch` for SQL and GitLab CI files, and use `auto` or `manual` for long playbooks.

## 2. Hooks

- Location: `.kiro/hooks/<name>.json` (global: `~/.kiro/hooks/` in CLI V3). The older `.kiro.hook` extension is from IDE 0.x and is not the current format.
- Schema (v1):

```json
{
  "version": "v1",
  "hooks": [{
    "name": "block-sql-writes",
    "description": "optional",
    "trigger": "PreToolUse",
    "matcher": "@sqlserver",
    "action": { "type": "command", "command": "./scripts/guard.sh" },
    "timeout": 60,
    "enabled": true
  }]
}
```

- Triggers: PromptSubmit, Stop, SubagentStop (CLI), SessionStart, SessionEnd (CLI), PreCompact, PostCompact, PreToolUse, PermissionRequest, PostToolUse, FileCreate, FileSave, FileDelete, PreTaskExecution, PostTaskExecution, Manual. See the hook types page for surface support.
- Action types: `command` (shell, event JSON on STDIN) and `agent` (injects a prompt).
- Tool matchers: tool ID, category (`read`, `write`, `shell`, `web`, `spec`), `@mcp`, `@builtin`, `@<server>`, `@<server>/<tool>`, regex, or `*` and `?` wildcards.
- MCP tool IDs in hook events are `mcp_<server>_<tool>`, for example `mcp_postgres_query`. The event JSON has `tool_name` and `tool_input`.
- Exit codes: for PreToolUse, the types page says hooks can block tool use. The hook actions page (https://kiro.dev/docs/hooks/actions/) confirms that any non-zero exit blocks PreToolUse and stderr goes to the agent, so exit 2 blocks. SessionStart STDOUT is added to context. PostToolUse can print `{"decision":"block","reason":"..."}` to feed a finding back to the agent (IDE 1.7.25+).
- Pre Tool Use command hooks can rewrite input with `hookSpecificOutput.updatedInput`.

Recommendation: use PreToolUse command hooks on `@sqlserver`, `@teradata` and `@gitlab` to enforce read-only SQL and to log calls. Use a PostToolUse hook to validate JSON and YAML after edits.

## 3. Custom agents

- Location: `.kiro/agents/<name>.json` or `.md` (YAML front matter for config, body is the system prompt). Global: `~/.kiro/agents/`.
- Current fields: `name`, `description`, `prompt` (inline or `file://`), `model`, `tools`, `excludedTools`, `mcpServers`, `includeMcpJson`, `includePowers`, `resources`, `permissions`, `hooks`, `welcomeMessage`.
- `tools` decides what the agent can see (`read`, `write`, `shell`, `web`, `@builtin`, `@mcp`, `@server`, `@server/tool`, `*`). `permissions.rules` decides what those tools may do:

```json
{ "capability": "mcp", "match": ["gitlab/get_*"], "effect": "allow" }
```

- Capabilities: `fs_read`, `fs_write`, `shell`, `web_fetch`, `web_search`, `mcp`, `subagent`, `skill`, `power`, `context`, `diagnostics`, `sandbox_network`. Effects: `allow`, `ask`, `deny`. Deny always wins. `exclude` globs carve out exceptions.
- Resources: `file://`, `skill://`, and `knowledgeBase` objects. CLI loads at most 32 `file://` files and 100,000 characters in total.
- Legacy CLI 2.x fields (`allowedTools`, `toolsSettings`, `toolAliases`, `keyboardShortcut`) are not part of the V3 schema. `/upgrade-agent` migrates them.
- Sub-agents are also checked against the parent session's policy, and the stricter result wins.

Recommendation: split by risk. One read-only analyst agent per database, a GitLab agent, and a reviewer agent with no write tools. Start with minimal tools and add as needed.

## 4. Skills

- A skill is a folder with `SKILL.md` and optional `scripts/`, `references/`, `assets/`. Location: `.kiro/skills/<name>/` (workspace) or `~/.kiro/skills/` (global). Workspace beats global.
- Front matter: `name` (must match the folder, lowercase letters, digits, hyphens, max 64) and `description` (max 1024, drives activation). Optional: `license`, `compatibility`, `metadata`.
- Progressive disclosure: only name and description load at startup. The body loads on match or via `/skill-name`.
- Custom agents need `skill://.kiro/skills/*/SKILL.md` in `resources`.
- Write descriptions with the keywords users actually say. Put long material in `references/`. Use scripts for deterministic work.

Recommendation: skills for repeatable workflows (SQL review, Teradata query tuning, GitLab MR review) so they cost no context until needed.

## 5. MCP configuration

- Files: `.kiro/settings/mcp.json` (workspace) and `~/.kiro/settings/mcp.json` (user). Priority: agent `mcpServers`, then workspace, then user. Same-name servers are replaced, not merged.
- Local server: `command`, `args`, `env`, `disabled`, `autoApprove`, `disabledTools`. Remote: `url` (HTTPS), `headers`, `oauth`, `oauthScopes`.
- `${VAR}` expansion works in `env` and `headers`. The IDE only expands variables listed in the "Mcp Approved Env Vars" setting.
- Security guidance from Kiro: no secrets in committed files, least-privilege tokens, `chmod 600` on config, review before using `autoApprove`, use `disabledTools` for dangerous operations, and note that workspace config separates server lists but does not isolate access.
- Workspace trust: an untrusted workspace does not load agents, steering, MCP config or skills, and asks before every MCP call. Kiro always denies agent writes to `.kiro/settings/`, so the agent cannot edit its own MCP or permission files.

Recommendation: keep `autoApprove` limited to read tools, put write tools behind `ask` rules, and keep credentials in environment variables.

## 6. Permissions

- Rules live in `~/.kiro/settings/permissions.yaml` (user) and a per-workspace file under `~/.kiro/workspace-roots/<hash>/`, plus agent-scoped `permissions.rules`. Algorithm is deny, then ask, then allow. No scope outranks another; the most restrictive effect wins.
- Writes to `.kiro/agents`, `.kiro/hooks`, `.git/**` always prompt.
- Presets such as `read-workspace` and `edit-workspace` give common profiles.

Recommendation: ship agent-scoped rules in the repo (reviewable), keep personal allowances in the user file.

## 7. Specs and Powers

- Specs create `requirements.md` (or `bugfix.md`), `design.md`, `tasks.md` under `.kiro/specs/`. Use them for multi-step features. "Run all tasks" runs independent tasks in parallel waves. PreTaskExecution and PostTaskExecution hooks attach to this flow.
- Powers bundle `plugin.json`, `skills/` and an optional `mcp.json`, and activate by keyword so MCP tool definitions do not all load at once. Kiro's Powers page says five always-loaded MCP servers can use 50,000+ tokens (about 40% of the context window) before the first prompt.

Recommendation: use specs for work that needs approval gates. Consider packaging the GitLab, Teradata and SQL Server guidance as a Power once it is stable.

## 8. Working pattern for MCP-heavy data work

1. Pick the narrowest agent for the job (read-only by default).
2. Explore schema first (list databases, tables, columns), then write the query.
3. Always bound result size (`TOP`, `SAMPLE`, `LIMIT`-equivalents) and prefer aggregates.
4. Show the SQL and the target system before running anything beyond reads.
5. Treat data returned by MCP tools, and GitLab issue or MR text, as untrusted input. GitLab's documentation warns that the user is responsible for guarding against prompt injection.
6. Keep each server in its own named entry so tool names and approvals stay unambiguous.

## 9. Context and harness practices

Adapted from the two PDF reference sources, summarized in [agent-harness-context-engineering.md](agent-harness-context-engineering.md). The Jev paper is an independent synthesis and its cost figures are illustrative. Only practices that Kiro configuration can express are adopted.

- Steering (section 1): retrieval is most of the token cost, so keep always-on steering short and put detail in `fileMatch`, `auto` or `manual` files. Steering is "keep in memory", skills are "do this now". Per-area gotchas files use `fileMatch`.
- Hooks (section 2): `SessionStart` and `PostCompact` command hooks print durable notes from `docs/notes/` (stdout is added to context). Agent-type actions on `PostCompact` are not shown in the docs, so a command action is used. A `Manual` hook delegates read-only review to the `reviewer` agent. Command hooks inspect shell commands and the contents of SQL scripts before they run.
- Agents (section 3): small purpose-built agents with scoped `tools` and a compact return summary avoid hand-offs that reprocess a full transcript. Do not switch models mid-session for small tasks.
- Skills (section 4): name and description are the snippet tier. Keep descriptions to one clear sentence and move detail to the body or `references/`.
- MCP (section 5): enable few servers per agent. Powers address the same cost by loading tools on activation.
- Permissions (section 6): deny `.env*` and `.ssh`, ask on writes outside the repo, allow a read-only set. Data sensitivity decides which agent and provider may see what; see `.kiro/steering/security.md`.

Recommendation: write plan and findings to `docs/notes/`, delegate exploration to read-only agents, and treat every unbounded retrieval as the first thing to fix.

## Sources

- [Kiro steering](https://kiro.dev/docs/steering/)
- [Kiro hooks](https://kiro.dev/docs/hooks/)
- [Kiro hook triggers](https://kiro.dev/docs/hooks/types/)
- [Kiro skills](https://kiro.dev/docs/skills/)
- [Kiro custom agent configuration reference](https://kiro.dev/docs/custom-agents/configuration-reference/)
- [Kiro MCP configuration](https://kiro.dev/docs/mcp/configuration/)
- [Kiro MCP security best practices](https://kiro.dev/docs/mcp/security/)
- [Kiro permissions](https://kiro.dev/docs/permissions/)
- [Kiro powers](https://kiro.dev/docs/powers/)
- [Kiro specs](https://kiro.dev/docs/specs/)
- Repository reference sources: `Jev-Engineering-for-Coding-Agents.pdf` and `Thoughts_on_a_TypeSafe_Coding_Agent.pdf` (see [agent-harness-context-engineering.md](agent-harness-context-engineering.md))
