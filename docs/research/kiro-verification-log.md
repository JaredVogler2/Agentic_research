# Kiro verification log

Status of each Kiro detail that earlier notes marked unverified. Date checked: 2026-12-12 (sandbox clock). No Kiro IDE or CLI was available to run, so "confirmed" means stated in the docs, not observed.


| Item | Status | Evidence | Action taken |
|---|---|---|---|
| PreToolUse exit code 2 blocks the tool and stderr reaches the agent | Confirmed (any non-zero exit blocks) | [Hook actions](https://kiro.dev/docs/hooks/actions/) | Comments and README updated. Tests in `tests/test_hook_scripts.py` cover the scripts' own exit codes |
| `PostCompact` agent-type action output | Corrected | [Hook types](https://kiro.dev/docs/hooks/types/) shows PostCompact with command stdin (`summary`, `summary_path`) and no agent action | `context-reload.json` now uses a command action that prints `docs/notes/current-state.md` |
| MCP matcher selectors `@teradata`, `@sqlserver`, categories `read`, `write`, `shell` | Confirmed | [Hook types](https://kiro.dev/docs/hooks/types/) lists `@server`, `@server/tool`, `@mcp`, categories, wildcards and regex. V3 tool IDs are `mcp_<server>_<tool>` | No change. Wildcard-safe: prefer `@server` selectors over hand-written `mcp_*` patterns, which `*` and `?` can over-match |
| `${VAR}` in MCP `env` and `headers` | Confirmed, with condition | [MCP configuration](https://kiro.dev/docs/mcp/configuration/) | Only variables listed in the IDE setting `Mcp Approved Env Vars` are expanded. Documented in README |
| `${VAR}` in MCP `url` | Still unverified | Not shown in [MCP configuration](https://kiro.dev/docs/mcp/configuration/) | GitLab host stays a literal placeholder (`gitlab.example.com`) to edit by hand. JSON cannot carry comments, so the note is in README |
| Global `~/.kiro/hooks` in the IDE | Still unverified | Docs describe global hooks for CLI V3 only ([Hooks](https://kiro.dev/docs/hooks/)) | Treat IDE global hooks as unsupported. Install hooks per project for the IDE |
| Relative hook command paths when the hook lives in `~/.kiro/hooks` | Still unverified | Not documented | Project hooks keep relative paths. Global installs must use an absolute script path |
| Windows `python3` versus `python` or `py` launcher | Still unverified | Not documented | Installers must detect the launcher and write it into hook commands |
| `kiro-cli` reading `~/.kiro/agents` with relative `file://` resources | Still unverified | [Custom agents reference](https://kiro.dev/docs/custom-agents/configuration-reference/) lists locations but not relative resolution for global agents | Use absolute or `~` paths for global agents, and test |
| Credit and token cost of the setup | Still unverified | Nothing measured yet | A measurement plan is a later deliverable. Report figures as measured or illustrative only |
