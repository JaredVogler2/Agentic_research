# Agent harness and context engineering

This note summarizes the two PDF reference sources in the repository root and maps the transferable practices to Kiro configuration in this repo.

- `Jev-Engineering-for-Coding-Agents.pdf` (12 pages). Called "the Jev paper" below.
- `Thoughts_on_a_TypeSafe_Coding_Agent.pdf`. Called "the TypeSafe notes" below.

## How to read these sources

- The Jev paper is an independent synthesis of the TypeSafe notes. It states that it is not affiliated with or endorsed by TypeSafe, and the notes themselves are informal design thoughts, not a product specification.
- The cost figures are illustrative arithmetic on list prices quoted in the notes (Opus 5/25 and Sonnet 3/15 dollars per million input/output tokens). Prices may have changed. The token-share table is an estimate, not a measurement.
- "Jev" is TypeSafe's decision model (typed choices, scores and probabilities for context, routing, tools and permissions). Kiro does not provide it. This repo does not assume it exists, and adopts only practices that can be done with Kiro steering, hooks, agents, skills, MCP configuration and plain files.
- Claims about how Kiro behaves come from the pages listed in [kiro-optimal-usage.md](kiro-optimal-usage.md). Where this note proposes something the Kiro docs did not confirm, it is marked unverified.

## What the sources argue

| Idea | Source claim |
|---|---|
| Retrieval dominates tokens | Reading files, searching and command output are roughly two thirds of processed tokens in a typical CLI session; writing code is 4 to 10%. The Jev paper cites Microsoft's fastcontext project: reading and searching were 46.5% of the main agent's tokens in GPT-5.4 trajectories. |
| Routing trap | A plan that goes frontier model, then cheaper model, then frontier again can cost more than staying on the frontier model, because each hand-off reprocesses context. With X=0.65, Y=0.12, Z=0.23 the illustrative cost is 6.19 against 4.15. |
| Tools crowd context | Tool schemas sit in the prompt on every turn and models pick among many tools poorly. Skills, which load a short description and defer detail, often do better than raw tool lists. |
| Compaction is query-blind | A summary written before the next question is known drops something that question needs. |
| Sub-agents are rare | Deciding what to pass in and what to merge back is hard. Read-only work parallelizes safely because it never contends for writes. |
| Restarts discard good state | Restart, then reload only the relevant old state. |
| Conditional instructions | Load instructions when a condition holds (front-end code, a directory). Every subdirectory should have a gotchas file. Skills mean "do this now", conditional instructions mean "keep this in memory". |
| Programmable permissions | Deny `~/.ssh` and `.env*`, read a script before running it, ask on writes outside the repo, allow a read-only set. |
| Security-aware routing | Choose models and providers by the sensitivity of the files a task touches, not only by cost and difficulty. |
| Background read-only work | Cross-model review and similar tasks are read-only functions of the codebase and can run without contention. |

## Mapping to this repo

### Bound retrieval (from both sources)

- `.kiro/steering/mcp-usage.md`: bound every result (`TOP`, `SAMPLE`, GitLab `per_page`, line ranges), metadata first, aggregates over rows, and write large outputs to a notes file and cite it instead of pasting them.
- Agent prompts for `teradata-analyst`, `sqlserver-analyst` and `gitlab-agent` repeat the bound and ask for a compact return summary.
- Rationale: if retrieval is most of the token bill, bounded retrieval is the largest saving available with no new tooling.

### Avoid the routing trap (Jev paper section II.A, VI)

- Use a custom agent with a small, purpose-built context for a subtask (scoped `tools`, `includeMcpJson`, `resources`) and have it return a short summary. Do not hand work to a second model and then back to the first for small tasks.
- Do not switch models in the middle of a session for a small task. The model is chosen per agent (`model` field) or per session, not per step.
- This is guidance, not a measurement. The 4.15 versus 6.19 figures are illustrative and depend on the provider's caching behavior, which this repo has not verified for Kiro.

### Tiered disclosure of tools (Jev paper section II.B, VII)

| Tier | Kiro mechanism | Repo practice |
|---|---|---|
| 1. Snippets | Skill name and description (loaded at startup), steering `auto` description | Short descriptions with the keywords users say |
| 2. Detail on demand | Skill body, `references/`, MCP tool schemas of enabled servers | Enable a server only for the agent that needs it |
| 3. Full docs | `manual` steering, `#[[file:...]]` references, files under `docs/` | Pull in only when asked |

- Keep few MCP servers enabled per agent. Scope `tools` to `@<server>` and set `includeMcpJson` deliberately.
- Kiro's Powers page makes the same point: five always-loaded MCP servers can use 50,000+ tokens before the first prompt.

### Durable state in files (Jev paper section II.C, II.E)

- Compaction is query-blind, so decisions, plans and findings go in files such as `docs/notes/current-state.md`, not only in the transcript.
- `.kiro/steering/context-hygiene.md` (always, short) states the rules. `.kiro/hooks/context-reload.json` reloads the notes at session start and after compaction.
- Restart cleanly when a session has drifted, then reload only the relevant notes.
- `SessionStart` STDOUT being added to context is documented, and the `PostCompact` hook here is a command action that prints the notes file. Whether a `PostCompact` agent action works is unverified, so it is not used.

### Conditional instructions (Jev paper section VIII)

- Steering inclusion modes are the conditional mechanism: `fileMatch` for `*.sql` and GitLab CI files, `auto` for GitLab work, `manual` for long playbooks.
- Gotchas files: `.kiro/steering/sql-gotchas.md` (fileMatch `**/*.sql`) and `.kiro/steering/gitlab-gotchas.md` (fileMatch on `.gitlab-ci.yml`). Add one per area as pitfalls are found. Subfolder `AGENTS.md` files are always loaded, so use them only for short rules.
- Skills versus steering: a skill is "do this now" (a workflow run on request). Steering is "keep this in memory" (rules that apply whenever a condition holds). Steering is reloaded when its condition matches again, a property the Jev paper wants and a one-off skill load may not have after a long session. Whether Kiro keeps steering through compaction is unverified.

### Sub-agent hand-off contract (Jev paper section II.D, VI)

- In: a one-sentence goal, the exact identifiers (project path and IID, database and table), the bound on results, and pointers to files, not pasted content.
- Out: at most about 15 lines, findings by severity, facts with their source (file and line, MR IID, table), and the path of any larger output file.
- Prefer read-only agents (`reviewer`, the analysts) for exploration. Read-only work does not collide with the main agent's edits.
- Before spawning a sub-agent, check the plan file for the same subgoal, and record the new subgoal there.
- Sub-agents are checked against the parent session's policy and the stricter result wins (Kiro custom agent reference).

### Programmable permissions (Jev paper section IV.A)

| Rule from the paper | Where it is applied here |
|---|---|
| Deny `~/.ssh` and `.env*` | `fs_read` excludes in all agents; `secret_guard.py` blocks those paths and shell commands that name them |
| Inspect script contents before running | `sql_guard.py` reads `*.sql` files named in shell commands to database clients and scans them for write statements |
| Ask on writes outside the repo | `security.md` rule; agents deny `fs_write` except `ask` on `**/*.sql` and `docs/**` |
| Allow a read-only set | Agent `permissions.rules` allow list, `autoApprove` limited to read tools |

The hook scripts are a second layer. The real controls are read-only database accounts and narrow GitLab token scopes. The hook input field names (`path`, `command`) and the exit-2 block contract were not fully confirmed in the Kiro docs, so test them locally.

### Security-aware routing (Jev paper section IX)

- `.kiro/steering/security.md` has a data sensitivity table for GitLab, Teradata and SQL Server content.
- Which model or provider may see which class of data is a policy decision for the team. Kiro steering cannot enforce it. Record the decision in the table.

### Background read-only review (Jev paper section X)

- `.kiro/hooks/post-change-review.json` is a `Manual` hook that asks the main agent to delegate a review to the read-only `reviewer` agent and to relay only its summary.
- A different model for the reviewer (cross-model review) can be set with the agent's `model` field. Confirm available model IDs in your Kiro version.

## Optional tools (unverified candidates, not installed)

The Jev paper lists these as candidates. This repo has not tested them and does not configure them.

- ast-grep: structural code search.
- ast-outline: structural outline for choosing which subtree to read.
- ripgrep or fff: fast path and content search.
- fastcontext: repo exploration sub-agent.
- rtk: tool-output compressor.
- headroom: context compressor.

The paper's own caveat applies: tools the model does not know how to use often do not help. Wrap any adopted tool in a skill that teaches its use.

## Not adopted

- Per-chunk visibility scoring, KV-cache-aware context assembly, a tool router, structured skills that attach and detach hooks, shared retrieval across background tasks, and subgoal locks. These need a custom harness, not Kiro configuration.
- Routing by a decision model. Model choice is manual here.

## Sources

- `Jev-Engineering-for-Coding-Agents.pdf` (repository root)
- `Thoughts_on_a_TypeSafe_Coding_Agent.pdf` (repository root)
- Kiro documentation pages listed in [kiro-optimal-usage.md](kiro-optimal-usage.md#sources)
