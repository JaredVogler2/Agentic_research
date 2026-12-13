# 14 · Rebuild conclusions and prepare a reviewable GitHub record

Work from the repository root. Read the [shared contract](../README.md), [lab protocol](../PROTOCOL.md), [pilot prompt](13-pilot.md), the actual committed preregistrations and the evidence under `$LAB_RUN`. Inspect `benchmark/evidence/report.py`, `integrity.py`, `publication.py`, the historical [tampering findings](../../independent-review/REVIEW.md) and `tests/test_evidence_integrity.py`. Build a local reproducible analysis and a separate sanitized publisher. **Do not start an agent, query a provider, change global settings or transmit anything to GitHub while executing this prompt.**

## 1. Reconcile frozen evidence before calculating outcomes

Implement `benchmark/lab/analysis.py` with a standard-library command `python3 -m benchmark.lab analysis --run-root "$LAB_RUN"`. Add `tests/test_lab_analysis.py`. Keep the analysis deterministic, offline and independent of the runner's claimed totals. Never rerun the participant, choose a favorable repeat or repair records in place.

1. Enumerate Stages 00 to 13 from the shared contract. Verify schema versions, stage and run IDs, revisions, environment pins, predecessor references, file digests and private completion records. Verify plan bytes against the preregistration commit and confirm ordering against the recorded execution revision. Treat the execution index as trusted local state. Document its inability to establish remote authenticity or protect against a writer with access to the index. Reject traversal, links outside the run, duplicate JSON keys, non-finite numbers, invalid units, unknown statuses and booleans substituted for counts.
2. Rebuild the frozen assignment order from the plan and seed. Reconcile control identities, randomized pairs, every intent including an unresolved start, attempt chains, meter windows, evidence receipts and exactly one independent grade per attempt. Reject unmatched IDs, duplicate terminal grades, unauthorised retries or children, overlapping inclusive charges, grade digest mismatches and changed frozen scopes. An explicit unstarted assignment has no attempts. Keep it in the denominator.
3. Recompute deterministic checks from authorized local artifacts in the evaluator boundary. Compare the complete score vector against stored grades. Human or live attestations require their own provenance and remain labeled. Separate accepted output, complete commitment, verified commitment and unsupported assertion. Require a real verifying event plus bound current evidence to count verification. An offline scripted correlation is a simulation. An unresolved or pending review cannot count as agreement.
4. Preserve all negative outcomes, preregistered quality-floor failures, honest skips and missing-cost reasons. These can appear in a valid public report. Missing, ambiguous or inconsistent **evidence** requires a diagnostic-only local summary with affected analyses unavailable, a nonzero exit, and refusal to publish. Do not overwrite a valid run, silently drop a task or infer a successful stage from the presence of a file.

Write `$LAB_RUN/14-analysis/{summary.json,EVIDENCE.md}` according to the shared fields. Add private `reconciliation.json`, `cohorts.json` and `report.md` with stable relative links and one row for each failed gate. Capture command, revision, prerequisites, observed status and failures. Record unsupported live services as `NOT RUN` and explicitly distinguish unknown from measured zero.

## 2. Answer the questions from the frozen plans

Lead with a table of decision, evidence type, metric, numerator, denominator, prespecified gate and limitations **per technique**. Separate development, independent holdout, scripted, direct MCP, live and human evidence. Preserve all preregistered arms. Distinguish insufficient evidence, observed failure, passing the local floor and eligibility for a next experiment. A passing pilot cannot justify rollout.

- For Stages 01 to 04 show domain sizes, modal whole-answer bound, forced-answer mass, violating classes and witnesses, exact reconstruction including shifted schemas, UTF-8 response bytes, calls, expansions, stale reuse and record images including refresh on failure. Preserve public and new synthetic strata separately. Keep the ordinary summary and revision check visible.
- For Stages 05 to 09 distinguish transport proof from correct answers. Report claims supported among all commitments, erroneous verified among verified and verified among all assignments. Count partial-page overclaims, stale commitments, lost obligations after compaction, discovery versus dispatch and tool success, and parent versus child accounting. Unobservable load events remain unknown.
- For Stages 10 to 12 report requirement and interaction failures, omitted-resource regressions and per-receiver packet effects. A packet delivered successfully can still lead to a wrong implementation. Only compare matched representation and receiver cells. Keep scripted controls separate from real receivers.
- For Stage 13 show assigned, attempted, completed, timed out, failed, abstained, pending, unstarted, accepted and incorrectly committed counts by family, arm and evidence source. Define overlap explicitly. Publish the paired difference in percentage points, discordant counts in both directions, first-attempt versus terminal acceptance and any candidate-only losses. Show pending bounds from rejecting to accepting all pending grades. Preserve the two controls outside task-level denominators and report all associated costs.
- For uncertainty, report exact finite counts for exhaustive synthetic populations. Counts from variants of a single fixture are dependent. Use descriptive paired tables for the four pilot pairs. Do not claim between-repository intervals, causal cost reductions or a production error bound. For future larger independent samples follow only a precommitted clustering unit, estimand, confidence level, resampling seed and replicate count. Mark absent prerequisites unavailable.

Aggregate usage by assignment **before** forming ratios. Include failed attempts, retries, recovery reads and delegates once. Show separately known totals, coverage, partial charges and reasons for missingness. Keep attributable Kiro credits, provider charges by currency, cache reads and writes, tokens, bytes, characters, elapsed time and active human minutes in separate columns. Never translate proxy sizes or model multipliers into billing. Report controls, setup and task charges separately and reconcile to the pilot total. For each complete-meter cohort divide summed credits by accepted assignments in that same cohort. Zero acceptances give an undefined ratio. A zero-cost observation with acceptances is a real zero. For an arm comparison additionally show the common fully covered matched pairs. Unbounded missing costs make savings inconclusive.

## 3. Extend the sole publication command

Add `--lab-run-root` to `python3 -m benchmark.evidence publish`. Make this a mutually exclusive path with legacy report inputs and `--comparison-out`. Keep the historical arguments mandatory for historical publication and preserve its byte-for-byte tests. A lab publication must explicitly set `--out`. Refuse mixed modes and output under the input root. Rebuild the complete analysis from original inputs and compare canonical bytes with Stage 14, including Markdown. Do not trust a supplied PASS, count, digest list or generated narrative.

Generate only the following files inside the new `<out>/<run_id>/` directory. Require a public run ID matching `[a-z0-9][a-z0-9_-]{0,63}` in full. Never derive it from a private path. Use an allowlist serializer, exact key sets, versioned schemas and controlled reason codes. No free-form fields from raw inputs may flow into public prose. Derive public IDs from ordinal assignment and pair positions, never private identities. Keep synthetic and live material separate. If the plan lacks release approval for granular live data, suppress all granular live rows, mark the suppression in the summary and publish only approved aggregates. Refuse publication if even the aggregates lack release approval.

| Public path | Required content |
|---|---|
| `summary.json` | Versioned shared Stage 14 summary, restricted to approved aggregate metrics, counts and reason codes. Include source and plan commit references, experiment gates, uncertainty methods and denominator definitions in the public report. |
| `assignments.jsonl` | One sanitized row per releasable Stage 13 assignment or control, including failures and unstarted rows. Use the exact layout below. |
| `report.md` | Template-generated decisions, scope and limitations, results by stage, paired and accounting tables, disclosure of suppressed data, reproduction commands, study revisions and next experiment. |
| `checksums.json` | JSON object with exactly `summary.json`, `assignments.jsonl` and `report.md` as keys and lowercase SHA-256 of published bytes as values. No self-hash. |

Define this precise public row schema in code and validate it on both export and readback. All keys are required. Use UTF-8, sorted object keys, finite JSON numbers, LF and one newline per record. This example is a **synthetic format illustration**, with no measured pilot result.

~~~json
{"accepted":null,"arm":"baseline","assignment_id":"A001","attempts":0,"calls":null,"complete":null,"credit_reason":"offline","credits":null,"evidence_type":"scripted","family":"projection","images":null,"order":1,"outcome":"unstarted","pair_id":"P01","role":"task","schema_version":1,"verified":null}
~~~

- `schema_version` is integer 1. `assignment_id` is a unique A plus three or more digits. `role` is task, positive_control or invalid_control. Tasks require `pair_id` P plus two or more digits, `order` 1 or 2, `family` projection or freshness and `arm` baseline or candidate. Controls have null pair and order, family control and arm control.
- `evidence_type` uses the shared vocabulary. `attempts` is a nonnegative integer. `calls` and `images` are nonnegative integers or null. `accepted`, `complete` and `verified` are booleans or null. `outcome` is accepted, rejected, abstained, pending, timeout, cancelled, failed, uncertain or unstarted. Preserve timeout separately from a passable stopped output.
- `credits` is a nonnegative finite number only for fully attributable real consumption. Its `credit_reason` must then be null. Otherwise credits are null with reason offline, unstarted, missing_meter, ambiguous, partial or suppressed. Never expose simulated credits in this field. Additional receiver pilots require a separately versioned export. Reject unknown fields.

Forbid traces, private file paths, raw prompts, workspace names, MCP payloads, screenshots, usage-account identifiers, tokens, credentials and customer-specific labels. Reject links, unsafe run IDs, secret-like strings and unexpected files. Render in a private staging directory, independently validate the redacted bundle and rename atomically into a new destination. A byte-identical repeat is a no-op. Refuse a conflicting existing directory. A checksum detects drift without certifying provenance. A later reader of the public files must be able to reconstruct the published paired counts from released rows and identify any aggregate that cannot be independently reconstructed.

## 4. Prove the checks, publish locally and prepare a handoff

Test accepted-after-retry accounting with two credits for a success, one for a failure, and one plus two for a second success. Require 6/2 = 3 credits per acceptance and 2/3 acceptance. Null one amount on the retry and require two fully metered assignments, one covered acceptance and three covered credits. Exercise zero acceptances, verified count zero, pending grades, all abstentions, false completeness and insufficient matched pairs.

Change a grade, receipt, plan, assignment, summary, upstream result plus downstream hash and a JSON integer to true in separate copies. Confirm failure before publication with no destination changes. Seed fake sensitive canaries in private text fields, attempt traversal and conflicting destinations, and test a public reader that rejects altered checksums. Verify both successful idempotent publication and publication of honest negative findings. Never commit injected canaries.

~~~sh
set -eu
: "${LAB_RUN:?Set LAB_RUN to the prepared lab run}"
python3 -m pytest -q -rs tests/test_lab_analysis.py tests/test_evidence_integrity.py
python3 -m benchmark.lab analysis --run-root "$LAB_RUN"
out=docs/research/kiro-evidence-lab/results
python3 -m benchmark.evidence publish --lab-run-root "$LAB_RUN" --out "$out"
python3 -m benchmark.evidence publish --lab-run-root "$LAB_RUN" --out "$out"
python3 -m pytest -q -rs
python3 installers/build_power.py --check
git diff --check
git status --short
~~~

Run `python3 .kiro/hooks/scripts/validate_config.py` with the exact changed UTF-8 text files, including untracked files slated for review. Inspect all four generated files and the public-reader result. Update the short progress log. Return the public paths, local run ID, test counts, limitations and an exact list of files eligible for a future commit. Never stage an ignored run, local execution index or a whole results directory.

**GitHub handoff.** Prepare a local pull-request draft naming the run ID, plan and code commits, decision table, denominators, negative results, missing evidence, reproduction steps, test commands and public checksum path. Include a review checklist for release approval and a note about what the public aggregates cannot prove. Do not send it. Only if a future operator separately authorizes GitHub writeback, verify the repository and base branch, use a new topic branch, stage only individually reviewed files, inspect the staged diff and secret scan, commit, push that branch and open a pull request against the agreed base. Never push to main, force-push, merge automatically or include private artifacts. Record the actual PR URL only after confirmation. If authorization or access is absent, report GitHub writeback as `NOT RUN` and retain the local package.
