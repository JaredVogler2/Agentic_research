# Measurement plan: Kiro setup cost and quality

**No credit or token results have been measured yet.** Every result cell below is empty and marked "to be measured". Numbers that appear in this document are documented limits or are labeled estimates.

## Goal

Find which Kiro setup gives the best review quality for the fewest credits and tokens, by running one fixed task under several setups and recording the same metrics every time.

The complementary [evidence-budgeted progressive-disclosure method](research/evidence-budgeted-progressive-disclosure.md) adds a configuration digest, evidence contracts, hash-linked disclosure receipts, and a deterministic offline gate. Its synthetic character measurements are not Kiro credit or token results; this live measurement plan remains necessary.

## Hypotheses

These are hypotheses to test, not findings.

1. Bounding retrieval (row, page and character caps on MCP output) lowers credits per run without lowering quality. Basis: the harness note reports that reading and searching dominate processed tokens. That is a claim from the reference PDFs (see `docs/research/agent-harness-context-engineering.md`), not something measured in Kiro.
2. Short always-included steering plus a role-specific custom agent lowers credits compared with no steering and every MCP server enabled, because fewer tool schemas and fewer irrelevant files are loaded.
3. Skills and hooks improve quality (fewer false positives, correct citations) at small credit cost.

## Variants

| Id | Setup |
|---|---|
| A (baseline) | No steering, all MCP servers enabled, default agent |
| B | Steering and custom agent (`gitlab-agent` or `teradata-analyst`) only |
| C | B plus `kiro-mcp-proxy` in front of the MCP servers (`proxy/README.md`) |
| D | C plus skills and hooks from `.kiro/` |

Change one thing between neighbouring variants so differences can be attributed.

## Tasks

Prompts are stored verbatim and must not change between runs.

- Task 1: GitLab merge request review, `benchmark/prompts/gitlab-mr-review.md`. The MR is a placeholder to be chosen (public or test MR with seeded issues).
- Task 2: read-only Teradata or SQL Server question, `benchmark/prompts/sql-read-task.md`, defined abstractly. No real data in this repository.

## Controls

- Same model in every run (record its name).
- Fresh session per run, no carried-over history.
- Same prompt text from `benchmark/prompts/`.
- At least 3 runs per variant and task. Use 5 or more if you want to compare variants (see Analysis).
- Record Kiro version and surface (IDE or CLI) per run. Do not mix surfaces within one comparison.
- Same MR state and same database state for all runs.
- Same account tier if possible. Credit accounting is per account.

## Metrics and where to read them

| Metric | Source | Status of the source |
|---|---|---|
| Credits consumed | CLI: `/usage` shows usage and remaining credits, and since Kiro CLI 3.1.0 the credits the current session has used. The status line can also show current usage percentage and remaining credits (`/settings display`). | Documented in the [slash commands reference](https://kiro.dev/docs/reference/slash-commands/) |
| Credits consumed (IDE) | IDE usage display | **Not found** in the pages fetched for this plan. Locate it in your IDE version and write down where you read it. Credits are consumed fractionally per request per the [billing page](https://kiro.dev/docs/billing/) |
| Context usage at end | CLI: `/context show` is documented as showing context rules and "context window usage" | Documented, exact output format not verified. IDE context indicator: not verified |
| Tool call count | Count from the session transcript | Manual |
| Proxy raw vs returned chars | `--stats-file` JSONL from the proxy (fields `tool`, `raw_chars`, `returned_chars`, `truncated`) | Measured by the proxy. It sees only MCP results through it, not Kiro's tokens. Its chars/4 figure is an estimate |
| Quality | `benchmark/rubric.md`, 0 to 5 per criterion | Manual, score blind to variant if possible |
| Wall time | Stopwatch or timestamps | Manual |

Take a `/usage` reading immediately before and after each CLI run and record the difference. Credits are billed per request, so a difference includes only the run you did if nothing else used the account meanwhile.

Static context cost (what is loaded before the first prompt) can be inspected without running Kiro: `python3 benchmark/audit_context.py --path .`. It counts characters and prints a chars/4 token estimate labeled as an estimate, and checks the documented limits (40,000 characters per always-included steering file and 100,000 total; 32 file resources and 100,000 characters for agent resources).

## Data recording

One row per run in a copy of `benchmark/results.template.csv`:

`run_id, variant, run_n, surface, kiro_version, model, task, credits_used, context_pct_end, tool_calls, wall_seconds, score_seeded_found, score_false_positives, score_citations, score_summary, proxy_stats_file, notes`

Leave a cell empty if you did not measure it. Do not estimate to fill it. Point `proxy_stats_file` at that run's own JSONL (start the proxy with a separate `--stats-file` per run).

## Analysis

```
python3 benchmark/summarize.py results.csv
```

The script prints the median, range and n per variant per metric, and reports how many runs are missing each metric. It never fills in missing values. With n below 5 per variant, report ranges and medians only and make no significance claims. Judge cost and quality together: a variant that saves credits but scores lower on the rubric is not an improvement.

## Results template

All cells are empty until measured. Fill with medians from `summarize.py`.

| Variant | Task | n | Credits (median, range) | Context % at end | Tool calls | Proxy raw chars | Proxy returned chars | Quality (sum of 4 criteria, max 20) |
|---|---|---|---|---|---|---|---|---|
| A | 1 | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured |
| B | 1 | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured |
| C | 1 | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured |
| D | 1 | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured |
| A | 2 | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured |
| B | 2 | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured |
| C | 2 | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured |
| D | 2 | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured | to be measured |

## Known gaps

- IDE credit display location was not found in the fetched docs.
- Whether `/context show` reports a percentage or a count was not verified.
- Proxy stats cover MCP output only. Steering, tool schemas and the model's own output are visible to you only through credits and context usage.

## Sources

- [Kiro slash commands reference](https://kiro.dev/docs/reference/slash-commands/) (`/usage`, `/context`, `/settings display`)
- [Kiro billing](https://kiro.dev/docs/billing/) (credits consumed fractionally per request)
- `docs/research/agent-harness-context-engineering.md` (retrieval share claim, from the reference PDFs)
