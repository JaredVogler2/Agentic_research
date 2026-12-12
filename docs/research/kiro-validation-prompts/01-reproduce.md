# 01 · Reproduce the four offline findings

Work as the implementing coding agent in the root of `JaredVogler2/Agentic_research`. Read this directory's [run instructions](README.md), then read sections 3.1–3.4 and Appendix A of [the paper](../when-can-a-coding-agent-stop-reading.md). Implement the replay, execute it, and hand off its machine-readable results. The intended result is a deterministic experiment that another developer can rerun without a Kiro account.

## Inputs and implementation

1. Add `replay` to a single CLI, `python3 -m benchmark.evidence`, in `benchmark/evidence/`. Follow the pytest style in `tests/test_benchmark.py` and add regression tests under `tests/`. Use the standard library for the runtime.
2. Take `--fixtures PATH` pointing directly at the directory containing `demo_jobs.json` and `expected_results.json`. Use the bytes from `ACP_test/reference` at `fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d`. Their Git blob IDs are `be0883ec2c26d20f432fccdb504ee08052283321` and `ef7583327b82a0461180e3c2c50e7ea37c43022a`, respectively. Read the pinned [MCP tool contract](https://github.com/JaredVogler2/ACP_test/blob/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/prompt_build_series/02_demo_mcp_server.md).
3. Load the actual pinned [proxy](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/proxy/kiro_mcp_proxy.py) and [synthetic upstream](https://github.com/JaredVogler2/Agentic_research/blob/f5124f9dfc5c8858a8d20908f3017f6c03c3027d/tests/proxy/fake_upstream.py). The corresponding blobs are `db9666fd7512cdd23ae39f26caf37564f5a2fdb1` and `91b09e0874ae804d23990b12ede06d83983ad552`. Compare source blob IDs before importing. If the working tree has evolved, read those versions from the pinned Git tree into a temporary directory. Preserve the current checkout. Keep all source inspection local after acquiring the pinned inputs.
4. Include the input fingerprints, source revisions, Python version, experiment version, run mode, measured and expected values, and each assertion outcome in `--out` as `replay.json`. Report a missing or mismatched input explicitly. Make a failed assertion produce a nonzero exit. Reserve expected numeric constants for assertions. Derive each observation from its input.

## Experiment 1 · What can the visible view distinguish?

Use the unchanged row order and all 12 jobs for the visible view. Nine are CC4. Six of those nine fall within 2026-12-01 through 2026-12-07 inclusive. Enumerate all 36 unordered pairs of CC4 jobs and swap only their actual hours in fresh copies. Independently compute the weekly sum and sorted contributing job IDs before and after each swap. Exactly 18 pairs change the answer. Compare each changed fixture's rendered view with that of the untouched fixture at the same cap.

Follow the Appendix A serialization exactly. Use Python's ordinary `json.dumps`, the proxy's default policy and character limit, and its own `bound_text`. Strip only the spill-path footer beginning with `; full output saved to ` for text comparison. Keep the truncation marker and statistics. Use a temporary private spill directory and count an actual spill read as a separate operation if one is performed. Record the denominator as 18 for every row.

| Row cap | Original visible characters | Changed answers with identical visible text |
|---:|---:|---:|
| 1 | 614 | 18 |
| 2 | 817 | 15 |
| 3 | 1,020 | 12 |
| 4 | 1,221 | 8 |
| 6 | 1,635 | 6 |
| 8 | 2,040 | 2 |
| 10 | 2,456 | 1 |
| 12 | 2,461 | 0 |

Separately project from all rows into an object with keys `actual_hours` and `source_job_ids` in that order. Assert 109 serialized characters for the original and zero collisions among 18 changed answers. Preserve the concrete cap-three witness. Swapping J101-04 and J102-02 changes the weekly answer from 12.25 to 11.25 hours while the rendered text remains identical. Record character lengths before protocol framing.

## Experiment 2 · What can a passing aggregate miss?

Recompute the five expected summaries, including their counts, sorted aircraft groups with hours and counts, and sorted source IDs. Assert the following results in the published case order.

| Case | Hours | Jobs | Distinct qualifying-size CC4 subsets with these scalar values |
|---|---:|---:|---:|
| all-cc4 | 17.75 | 9 | 1 |
| inclusive-week | 12.25 | 6 | 3 |
| one-aircraft-week | 4.75 | 2 | 2 |
| endpoints-included | 2.25 | 1 | 1 |
| empty-valid-window | 0 | 0 | 1 |

Enumerate subsets of the nine CC4 jobs. Of 84 six-job subsets, three share the expected weekly sum, and exactly one has the expected IDs. Of 36 pairs, two share the 4.75-hour sum. Enumerate row sets reachable by a valid contiguous inclusive date window with an optional single-aircraft filter, including empty and unbounded windows. Deduplicate row sets. Check that each published scalar pair identifies only its expected row set within this narrower family.

Run a deliberately mistaken implementation that substitutes `planned_hours == 0` for the CC4 predicate. Show that the two predicates agree on all 12 original rows and both implementations pass all five published summaries. Change J102-03's planned hours from zero to one in memory. The contract-correct weekly implementation still returns 12.25 hours and six jobs. The mutant returns 11.50 and five. Preserve both actual ID lists.

## Experiment 3 · Where was the size reduction counted?

Call the pinned fake upstream's `list_items` directly using an empty argument object. Count 100 returned rows and 4,142 text characters. Then pass the same request through the pinned proxy's `clamp_args` using the actual tool schema and default policy. Assert that the upstream receives `per_page=20`, returns 20 rows and 829 text characters, and that `bound_result` reports 829 raw, 829 returned, and `truncated=false`. Record the counterfactual difference of 3,313 characters and the proxy's within-page difference of zero in separate fields. Label the former as an offline paired comparison. Leave tokens and credits unmeasured.

## Experiment 4 · Can a previous answer be reused?

Each trial starts from the untouched fixture. For columns below compute the number of edits that retain the original property. “Old rows unchanged” compares full records refetched by the original contributing IDs. “Full summary” includes total, count, sorted groups and sorted IDs.

| Edit family and query | Trials | Same total | Same IDs | Same full summary | Old rows unchanged |
|---|---:|---:|---:|---:|---:|
| Append `-replacement` to one CC4 job ID, all CC4 | 9 | 9 | 0 | 0 | 0 |
| Transfer 0.25 hours between one unordered pair of CC4 jobs on different aircraft, all CC4 | 27 | 27 | 27 | 0 | 0 |
| Move one excluded CC4 job to 2026-12-04, inclusive weekly query | 3 | 0 | 0 | 0 | 3 |
| Add 0.25 actual hours to one CC3 job, all CC4 | 3 | 3 | 3 | 3 | 3 |

For transfers, subtract from the earlier row and add to the later row in the fixture. Assert 39 answer-changing edits, 36 stale full summaries accepted by a total-only check, three missed weekly entrants under the old-row check, and three irrelevant controls whose whole-fixture digests all change.

## Execute and hand off

With the fixture and run paths from the [run instructions](README.md), run the following from the repository root.

```sh
python3 -m benchmark.evidence replay --fixtures "$FIXTURES" --out "$RUN/01-replay"
python3 -m pytest -q
```

Run replay twice into fresh output directories and compare measurements, allowing explicitly identified execution metadata to differ. Include negative tests for a missing fixture, a changed source fingerprint, and at least one intentionally wrong expectation that makes the assertion runner fail. Preserve results and diagnostics even when an assertion fails. Hand off the command, output location, failing cases if any, and the next prompt, [02 · Build the behavior oracle](02-oracle.md). Mark the evidence as local Python replay of synthetic data.
