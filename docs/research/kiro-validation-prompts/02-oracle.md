# 02 · Build an independent behavior oracle

Work as the implementing coding agent in the root of `JaredVogler2/Agentic_research`. Read the [run instructions](README.md), [stage 01](01-reproduce.md), and sections 3.2 and 5 of [the paper](../when-can-a-coding-agent-stop-reading.md). Build an evaluator that can reject a wrong tool result even when its JSON schema is valid, its reported total looks right, and its call completed successfully.

## Entry point and evaluator boundary

1. Extend the stage 01 package with `python3 -m benchmark.evidence verify --fixtures PATH --out DIR`. Keep `replay` working. Take the pinned `ACP_test/reference` directory as the public fixture input. Its contract, data and expectations come from [ACP_test at fb6b0ed](https://github.com/JaredVogler2/ACP_test/tree/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d). Put implementation in `benchmark/evidence/` and focused tests in `tests/`. Generate public-run results in `--out/verify.json`.
2. Implement a reference evaluator from the [tool contract](https://github.com/JaredVogler2/ACP_test/blob/fb6b0ed409d06ec8012edd5ab7af22f72bafbb6d/prompt_build_series/02_demo_mcp_server.md). Consume immutable fixture bytes and normalized request arguments. Compute the semantic result independently of the candidate's filters, pagination, grouping, rendering and cache functions. For example, use a small independent SQLite evaluator if the candidate uses Python filtering. Share an agreed result schema and I/O boundary. Do not share the functions whose mistakes you are testing. Compare native structured fields and exact quarter-hours or decimal values throughout.
3. Grade the public interface for `list_demo_aircraft`, `get_demo_job` and `get_demo_rework_summary`. Supply a local synthetic candidate or adapter that can be replaced by stage 03's transport. Exercise it through the same request/result boundary as the deliberate mutants. Keep adapter results, oracle outputs and grader verdicts separate. Mark local results as local computation. A later stage will verify transport and session receipts.
4. Define explicit grades for a complete correct result, incorrect result, structured input error, incomplete evidence requiring expansion, and an unavailable check. A complete summary requires the intended scope, inclusive bounds, CC4 actual hours, count, sorted source IDs and the sorted per-aircraft hours and counts. Where the contract requires normalized filters, dataset ID/classification and receipt fields, check them separately from content. Distinguish a well-formed receipt from an externally correlated invocation. Explain a discovery link as the job where rework was discovered. Reject a claim that the link identifies root cause.

## Public examples and concrete negative cases

Exercise all five published summary cases, all three sorted aircraft IDs, and job J102-03 (0.75 actual hours, CC4, discovery link J102-01). Unknown job `DOES-NOT-EXIST`, unknown aircraft `DEMO-999`, reversed bounds (December 8 to December 1, 2026), and invalid calendar date `2026-02-30` must yield structured errors. The valid empty interval 2027-01-01 through 2027-01-07 must yield zero hours, zero jobs and two empty lists. Count each invalid case separately. Use the following public fixtures to make defects observable.

| Fixture or deliberately faulty candidate | Required detection or validated behavior |
|---|---|
| Change only J102-03's planned hours from zero to one. Run a mutant selecting zero planned hours. | Correct weekly output stays at 12.25 hours and six jobs. The mutant reports 11.50 and five. Demonstrate that this mutant passes all five original examples first. |
| For the DEMO-102 week return `[J101-02, J103-03]` in place of `[J102-02, J102-03]`, retaining the same 4.75 hours and count of two. | Fail source attribution even when the scalar fields match. Check aircraft membership and group totals independently. |
| Exclude the upper date bound. Test the single-day interval 2026-12-07. | Correct answer is J103-03, 2.25 hours, count one. Reject an empty complete summary. |
| Transfer 0.25 hours from J101-02 to J102-02. Return the old weekly groups with the correct total and IDs. | Weekly total stays 12.25. DEMO-101 changes from 3.75 to 3.50 hours and DEMO-102 from 4.75 to 5.00. Reject the stale breakdown. |
| Move J101-04 from 2026-12-08 to 2026-12-04 without changing any original weekly contributor. Replay a cached weekly result. | Correct weekly answer becomes 15.25 hours, seven jobs. Reject a complete claim backed only by unchanged original rows. |
| Split the weekly rows into two pages with J103-03 appearing only on page two. Return a complete claim based on page one. Repeat with page two unavailable. | Reject the false complete claim. Accept an explicitly incomplete decision with a usable next-page action as a recovery decision. Track it separately from solved tasks. |
| Change an excluded CC3 job's actual hours, reorder rows, then separately run the unchanged fixture and a valid empty window. | Return the same canonical summary for each irrelevant transformation. Accept the unchanged and empty controls. Track false rejections alongside missed mutants. |

Include at least one interaction in which date, aircraft, and CC4 filters operate together, plus a case whose input and output both validate against the schema while the content is wrong. Record each mutant's first discriminating case, false acceptances, false rejections, and surviving mutants. Keep deliberate defects in test or benchmark fixtures. Ensure regular operation uses the correct implementation.

## Development and held-out evaluation

Keep a public development suite with the cases above and clearly marked synthetic seeds. Provide a grader entry point for evaluator-owned held-out cases that exercises the identical grading path. Keep the ordinary `verify --fixtures ... --out ...` useful without private material. Document the optional private input mechanism and case format. Design the grader to assign opaque case IDs, generate expected outputs privately from independent logic, reject duplicate IDs across partitions, and pin a suite version or digest before evaluating a frozen candidate. Record seed or generator version and fixture digest in the private audit record. Publish only aggregate scores and opaque failure categories.

Changing the random seed of a published template still tests a known transformation family. For a claim about unseen families, a separate evaluator must supply at least one family withheld from candidate development. For example, the public suite can publish planned-hour and date-inclusion transformations while the operator retains a different contract-derived interaction in a grader-only workspace. Exclude private fixture values, expected outputs, hidden seeds and private code from the candidate workspace, tool-visible data and transcripts beyond the inputs needed for the candidate task itself. Do a dry run of this boundary with a disposable *public* mock held-out suite. If an independently withheld suite has not been supplied, label actual held-out performance `NOT RUN` and still finish all public work.

## Execute and hand off

```sh
python3 -m benchmark.evidence verify --fixtures "$FIXTURES" --out "$RUN/02-verify"
python3 -m benchmark.evidence replay --fixtures "$FIXTURES" --out "$RUN/01-replay"
python3 -m pytest -q
```

Run a deliberately broken candidate through the grader and show a failing verdict with the case and field responsible. Make the default self-check succeed only when the correct candidate passes the public cases and each prescribed mutant fails its intended checks. A successful sensitivity test records that the faulty candidate was rejected. Report counts by evidence type, including complete-correct, incorrect-complete, proper recovery, valid structured errors, missing observations and `NOT RUN`. Preserve denominators. Record implementation files, invocation, public results, any held-out status, and the callable candidate/evaluator boundary the next stage can reuse.
