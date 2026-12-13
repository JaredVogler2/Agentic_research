# Build and validate evidence-preserving tools for Kiro

Use these nine prompts in a coding-capable Kiro session opened at the root of `Agentic_research`. The project starts with the paper’s four reproducible failures, builds a tool and an independent grader, then tests whether the change improves the cost of **accepted** work. Stages 00–08 have an offline path. Stages 05 and 07 specify live Kiro requirements. The current implementation only records NOT RUN for live requests. [Research paper and runnable reference experiment](../when-can-a-coding-agent-stop-reading.md)

## Start in Kiro

Paste this as the first message. It gives Kiro a file to execute and a stopping point.

> Read `docs/research/kiro-validation-prompts/README.md` and `00-preflight.md` in that directory. Execute stage 00 in this checkout. Build its deliverables, run its checks, and record the actual results and the command for stage 01. Keep generated runs local.

For the next stage, send “Read the series README and execute `01-reproduce.md`” and continue down the table. To run the entire offline project in one session, send “Execute stages 00–08 in order. After each passing gate, continue to the next stage. Use the offline paths for canary and trial, then produce the report.” Find the generated report at `$RUN/08-report/report.md`. A new session can resume from the last stage’s evidence file. For CLI use a coding agent with workspace write and local test execution capability. The repository’s read-only reviewer is suitable for review tasks inside the trial.

| Stage | Deliverable | What demonstrates success |
|---|---|---|
| [00 · Preflight and harness](00-preflight.md) | Pinned inputs, baseline test record and CLI entry point | A clean run establishes which source bytes, tests and client were available. |
| [01 · Reproduce the paper](01-reproduce.md) | Deterministic replay of four findings | Actual code reproduces view collisions, a surviving wrong predicate, the paging counter discrepancy and the stale-row cases. |
| [02 · Build the independent verifier](02-oracle.md) | Behavioral oracle, discriminating tests and grader boundary | A correct alternative passes. Plausible wrong implementations fail for the intended reasons on changed data. |
| [03 · Implement exact and expandable MCP views](03-views.md) | Ordinary summary, versioned compact result and evidence expansion | Supported questions remain answerable after transport. Incomplete or stale results trigger an explicit recovery path. |
| [04 · Instrument paging and recovery](04-metering.md) | Per-stage and per-task measurements | Replaying the same workload distinguishes request clamping, result truncation and later page reads. |
| [05 · Record a Kiro canary](05-kiro-canary.md) | Offline transcript tests and an optional live ACP client | A real invocation can be distinguished from simulated messages, a missing receipt and an interrupted turn. |
| [06 · Build and compare the controller](06-controller.md) | Stop, expand and review policies plus a spec handoff comparison | A controlled trace shows both a rescued result and a result spoiled by unnecessary intervention. |
| [07 · Run a held-out trial](07-held-out-trial.md) | Paired assignments, isolated grader and outcome ledger | Every assigned task has a disposition, including abstentions, timeouts and failed runs. |
| [08 · Analyze and decide](08-report.md) | Rebuildable report with limitations and a decision for each hypothesis | The evidence supports a scoped conclusion, or the report identifies exactly which measurement is missing. |

## Shared run contract

Run shell examples from the repository root. The following values are local defaults. Set them again after opening a new shell, or use the paths recorded at stage 00. On Windows use equivalent absolute paths and the available Python launcher.

```sh
export FIXTURES="$PWD/.kiro-validation/sources/ACP_test/reference"
export RUN="$PWD/.kiro-validation/dev"
```

- **Inputs.** `$FIXTURES` is the directory containing `demo_jobs.json` and `expected_results.json`. Use the frozen ACP fixture and proxy revisions specified in stage 00. The frozen reference copies are local inputs. Keep the old proxy available for replay as you change the working version.
- **Implementation.** Extend the repository under `benchmark/evidence/` with the shared entry point `python3 -m benchmark.evidence`. Add focused tests alongside existing tests. Each stage introduces its own subcommand. Commands in the prompts describe the interface Kiro will build. Stage 00 supplies the starting package. Later subcommands become runnable at their stage.
- **Evidence.** Keep generated files in `$RUN/<stage>`, with stage directories named `00-preflight`, `01-replay`, `02-verify`, `03-views`, `04-metering`, `05-canary`, `06-controller`, `07-trial` and `08-report`. In each directory write `EVIDENCE.md` with the command, input revisions, expected and observed outcome, artifact paths, failures or skips, and the next stage. Record whether each result came from a deterministic function, simulated transport, direct MCP, live Kiro or a human grader. Keep test records free of credentials and private tool payloads.
- **Resume.** Before changing code, read the previous evidence and rerun its smallest acceptance check. Fix a broken prerequisite before running a dependent comparison. A missing live client, meter or reviewer leaves that specific result unmeasured. Continue the offline work. Give fresh paid attempts distinct run IDs. Reopening evidence or regenerating a report must never launch an agent.
- **Test data.** The checked-in fixture, appendix, prompts and answer tables are development data. Give the coding agent public tasks and examples. A separate grader controls private holdout inputs and expected outcomes. Use fresh workspaces for trial subjects so the coding agent cannot read the research answers or modify its grader. A hidden file in a readable repository does not provide isolation.
- **Units.** Record characters, calls, elapsed time, active human minutes, tokens, dollars and Kiro credits in their respective units. Preserve the distinction between zero and unavailable. A content reduction is a finding about the payload. A cost claim requires actual accounting and an independently accepted outcome.

The shortest useful milestone is stage 02. It gives the project a regression suite capable of catching a wrong business rule that passes all five published summary cases. Continue through stage 04 to compare tool representations locally, or through stage 08 for an end-to-end evaluation.
