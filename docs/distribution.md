# Distributing this Kiro setup to many machines and accounts

Nothing in the files is account-specific. Accounts differ only by sign-in and by the environment variables and approvals set on each machine. Config location details and sources are in [kiro-config-locations.md](research/kiro-config-locations.md). Kiro behavior here comes from the docs and was not run on a live Kiro install.

## Choose a route

| Route | Gives you | Use when |
|---|---|---|
| Installer, user scope | steering, hooks, agents, skills, proxy in `~/.kiro` | Personal machines, the Kiro CLI |
| Installer, workspace scope | the same under `<project>/.kiro` | Kiro IDE hooks (global IDE hooks are undocumented), team repos |
| Power | skills, steering, a disabled proxy MCP entry | Kiro IDE and CLI V3 users who only want skills and rules |
| MDM or Group Policy | steering files in `~/.kiro/steering` | Enforcing team steering, as the [steering docs](https://kiro.dev/docs/steering/) describe |
| Configuration Sync | steering in Kiro Web cloud sessions | Web only, opt-in, per the steering docs. Other artifacts were not verified |

The Power cannot carry the guard hooks, because plugin hook handlers do not use native exit-code blocking ([Create powers](https://kiro.dev/docs/powers/create/)). Hooks and agents come from the installer.

## Installer

Requires Python 3.8 or newer and nothing else. No network, except `--update`.

```
# macOS and Linux
git clone https://github.com/JaredVogler2/Agentic_research.git
cd Agentic_research
bash installers/install.sh --dry-run
bash installers/install.sh --yes
```

```
# Windows PowerShell 5.1 or 7
git clone https://github.com/JaredVogler2/Agentic_research.git
cd Agentic_research
powershell -ExecutionPolicy Bypass -File installers\install.ps1 --dry-run
powershell -ExecutionPolicy Bypass -File installers\install.ps1 --yes
```

`install.ps1` is untested: no `pwsh` was available when it was written. It only finds Python 3 (`py -3`, `python`, `python3`) and runs `install.py`. Run `--dry-run` first on Windows.

| Flag | Meaning |
|---|---|
| `--scope user\|workspace` | `~/.kiro` (default) or `<target>/.kiro` |
| `--target DIR` | Project directory for workspace scope (default: current directory) |
| `--components a,b` | From `steering,hooks,agents,skills,mcp,proxy`. Default is all except `mcp` |
| `--dry-run` | List planned actions, write nothing |
| `--uninstall` | Remove files this tool installed and that are still unmodified |
| `--force` | With `--uninstall`, also remove modified files after backing them up |
| `--yes` | Skip the confirmation prompt (required when not interactive) |
| `--update` | `git pull --ff-only` in the clone, then install |
| `--python CMD` | Python launcher written into hook commands |
| `--verbose` | Also list unchanged files |

Behavior:

- Idempotent. Files are compared by sha256. A second run changes nothing and creates no backups.
- A destination file that differs from the new content and from the version installed earlier is copied to `<file>.bak-<timestamp>` before it is replaced. Your edits are never lost.
- `~/.kiro/.agentic-research-manifest.json` lists installed files and hashes. Uninstall removes only unmodified listed files and leaves everything else.
- `mcp` is merged. Missing servers are added with `"disabled": true`. Existing servers and other keys are kept. A backup is made first. Invalid JSON stops the merge with no change.
- Hook commands are rewritten to the detected Python and, for user scope, to the absolute installed script path.
- `.env` files and secrets are never read or copied.
- Exit code is non-zero on failure (1 for errors, 2 for bad usage).

## What differs between the IDE and the CLI

- Global hooks: documented for CLI V3 only. For the IDE install hooks per project with `--scope workspace --target <project> --components hooks` (unverified whether the IDE loads `~/.kiro/hooks`).
- Skills: CLI 3.7.1+ also reads `.agents/skills/`. Both read `~/.kiro/skills/`.
- Custom agents inherit default steering, skills and AGENTS.md in the CLI unless `kiro-cli settings chat.disableInheritingDefaultResources true`.
- `Mcp Approved Env Vars` is an IDE setting. For the CLI, confirm how env var approval is presented (not verified here).
- Agents use relative `file://` resources. Whether they resolve from `~/.kiro/agents` is unverified, so prefer workspace scope for agents until tested.

## Per account and per machine

1. Install Kiro and sign in. Sign-in is per account. Nothing in these files names an account.
2. Set environment variables for the servers you use. Names are in `.env.example`; never put values in files.
   - macOS and Linux: `export GITLAB_TOKEN=...` in your shell profile.
   - Windows PowerShell: `setx GITLAB_TOKEN "..."`, then restart Kiro so it sees the variable. `setx` stores the value in the user environment.
3. In Kiro settings, add the variable names to `Mcp Approved Env Vars`. Without this, `${VAR}` in `env` and `headers` is not expanded.
4. Edit `mcp.json` (the GitLab host is a literal placeholder because `${VAR}` in `url` is undocumented), then set `"disabled": false` on the servers you use.
5. Servers that use OAuth sign in once per declaration. Declare each server in one file only.
6. Open the project in Kiro and trust the workspace.

## The Power

Powers panel, then Add Custom Power, then import from the folder `power/kiro-agentic-research` or from the GitHub repository URL ([Create powers](https://kiro.dev/docs/powers/create/)). The MCP entry `bounded` is disabled and runs the proxy with `uvx` from the repository, using `KIRO_MCP_PROXY_CONFIG` to find your proxy config. Steering files in the power carry no inclusion front matter, because the power steering format documents none. `power/` is generated: run `python3 installers/build_power.py` after changing `.kiro/`. A test fails if it drifts.

## Upgrade and uninstall

- Upgrade: `bash installers/sync.sh` or `installers\sync.ps1` pulls with `--ff-only` and reruns the installer. Locally edited files are backed up, not lost.
- Many machines: run the same command from a scheduled task or your configuration management tool. It needs only Python and git.
- Uninstall: rerun the installer with `--uninstall`. Files you edited are kept; add `--force` to back them up and remove them. Merged MCP servers you did not edit are removed.
