# Kiro evidence-preserving tools validation report

## Scope and verdict

Status: **PASS**. Mode: `offline-scripted-public-validation`.

Strongest conclusion: the local deterministic evidence establishes concrete information-loss, verification, transport and metering behavior on the pinned synthetic fixture. It does **not** establish lower Kiro credits or production coding-agent quality.

Adoption decision: **ANOTHER EXPERIMENT**. Retain the simpler domain summary and exact view as trial arms; do not claim Kiro savings without confirmatory live evidence.

## Assignment flow

| Group | Assigned | Launches | Autonomous finishes | Timeouts | Failed starts | Partial | Incorrect | Unresolved | Pending review | Timeout-passable | Accepted | Acceptance range |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| family:acp | 25 | 25 | 25 | 0 | 0 | 1 | 5 | 0 | 0 | 0 | 19 | 76.0% to 76.0% |
| family:coding | 15 | 18 | 9 | 3 | 3 | 0 | 3 | 3 | 3 | 2 | 6 | 40.0% to 60.0% |
| family:gitlab-review | 6 | 6 | 6 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 5 | 83.3% to 83.3% |
| family:sql-read | 6 | 6 | 6 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 5 | 83.3% to 83.3% |
| arm:active-controller | 5 | 6 | 3 | 1 | 1 | 0 | 0 | 1 | 1 | 1 | 3 | 60.0% to 80.0% |
| arm:bounded-proxy | 9 | 9 | 9 | 0 | 0 | 1 | 3 | 0 | 0 | 0 | 5 | 55.6% to 55.6% |
| arm:exact-no-expansion | 5 | 5 | 5 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 3 | 60.0% to 60.0% |
| arm:exact-with-expansion | 9 | 9 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 9 | 100.0% to 100.0% |
| arm:fixed-verifier | 5 | 6 | 3 | 1 | 1 | 0 | 0 | 1 | 1 | 1 | 3 | 60.0% to 80.0% |
| arm:ordinary-summary | 7 | 7 | 7 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 6 | 85.7% to 85.7% |
| arm:raw-direct | 7 | 7 | 7 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 6 | 85.7% to 85.7% |
| arm:shadow-controller | 5 | 6 | 3 | 1 | 1 | 0 | 3 | 1 | 1 | 0 | 0 | 0.0% to 20.0% |

Retries are attempts within their original assignment. Timeout-passable patches are separate from autonomous finishes. Pending reviews remain unknown.

## Cost and accounting

- Assigned: 52; independently accepted: 35; acceptance: 67.3%.
- Completely Kiro-credit-metered assignments: 0; coverage: 0.0%.
- Kiro credits per accepted assignment: **unavailable**. No missing cost was imputed as zero.
- Provider charges, human minutes, characters and calls remain separate units.
- Missing-cost sensitivity: **inconclusive**. There are no attributable Kiro credits, covered matched assignments, or prespecified plausible bounds.

The arithmetic fixture passed: two accepted assignments consumed six credits across all three assignments and retries, producing 6/2 = 3 credits per acceptance and 2/3 acceptance. Making one retry cost unknown reduced full-assignment coverage and excluded that assignment rather than imputing zero.

## Primary offline comparison

- Status: `offline-public-diagnostic`.
- Matched public tasks: 7; ordinary-summary accepted: 6; exact-with-expansion accepted: 7.
- Descriptive acceptance difference: 14.29 percentage points.
- Paired discordance: treatment-only 1, baseline-only 0.
- Credit cost ratio: unavailable. Uncertainty interval: unavailable because there is one synthetic repository/fixture.

This public scripted diagnostic cannot support a promotion decision.

## Behavioral grading

- ACP queries: 25 graded; 19 semantically correct; 14 with correct attribution; 8 grouping checks passed; 13 exact-view claims omitted grouping; 19 complete-coverage results; 15 freshness confirmations; 5 correct structured errors.
- SQL queries: 6 graded; 5 semantically correct; 5 with correct row attribution; 5 grouping checks passed; 5 complete-coverage results; 6 freshness confirmations.
- Reviews: 6 graded; 2 seeded findings recalled; 0 false findings; 2 correct citation outcomes.
- Patches: 15 graded; 8 protected public-interface test passes; 9 diff-only reviewer accepts; 3 reviews pending.
- Verified complete commitments: 45; independently rejected verified commitments: 10; conditional erroneous-verification rate: 22.2%; verified commitments among assignments: 86.5%. No live zero-error upper bound is reported.

## Operational diagnostics

- Assigned cache-state strata: cold 22/27 accepted and warm 13/25 accepted. Cache behavior itself was not observed.
- Assignment-order accepted/assigned: position 1: 9/14; position 2: 9/14; position 3: 8/14; position 4: 4/5; position 5: 5/5.
- One fixed scripted model and one offline surface were used. Runtime drift was not observed.
- Expansions: 1 assignment (1.9%); retries: 3; repairs: 2 accepted and 0 introduced errors.
- Per-assignment calls median/p90: 1/2; recovery reads: 0/0; visible characters: 773/1,009.
- Reviewer agreement: 12 of 15 observed decisions. Accounting coverage by outcome remains machine-readable in the local generated summary.

## Controller and handoff

The scripted active controller rescued `missing-page-rescue`, `beneficial-review`, `cheaper-expansion`, `stale-handle-new-row`, and `missing-receipt`, and spoiled `harmful-review`. These are deterministic harness cases, not causal estimates.

All four scripted receiver/format cells delivered their packets and failed the hidden composition check. Live Kiro and second-agent receiver comparisons were not run.

## Prespecified gate status

The paper's quality, credit-ratio, human-review and zero-error thresholds are illustrative. The offline trial manifest did not freeze them as confirmatory gates. Every confirmatory gate is therefore **UNAVAILABLE**, not failed or passed.

## Hypothesis decisions

- **Evidence-preserving view:** SUPPORTED LOCALLY on the pinned synthetic fixture.
- **Lower Kiro credits per acceptance:** UNMEASURED. Zero assignments have attributable Kiro credit coverage.
- **Controller improves accepted work:** SCRIPTED HARNESS ONLY. Offline replay contains both rescues and a spoiled correct result; there is no randomized live cohort.
- **Compact spec transfers better:** UNMEASURED. All receiver/format cells are scripted and live receivers were unavailable.
- **Adoption:** ANOTHER EXPERIMENT. Retain ordinary summary and exact projection as live trial arms; do not claim savings.

## Limitations

- All assignment outcomes are scripted public-fixture diagnostics, not Kiro performance measurements.
- No Kiro credits, provider charges, cache accounting or active human minutes were observed.
- One synthetic fixture and repeated transformations do not estimate production risk or between-repository uncertainty.
- Pending staff reviews remain unknown and are shown as acceptance ranges.
- Live Kiro, second-agent and confirmatory held-out comparisons were not run.

## Rebuild inputs

- `assignments.json`: `fb08e0ab10da4320ef98d8fb9933961af18f11b6fd569942154605441df057d2`
- `attempts.jsonl`: `9f6951b7d37b74921abccaef539f9e2e74d226c7478c61931754a9f39b85f2df`
- `grades.jsonl`: `4696d6f615a918fa6f5ca0ce717dafd1847d48a873716518bd41107a74ff8b25`
- `manifest.json`: `f184b874accc281e77056488748e16b2c58dca7df7daade607041bac8cc27370`
- `summary.json`: `be034c9c3afec2b4238a860b45bbbb86c702b082d794a8574a615201e3c8a7c3`

These hashes identify the ignored local Stage 07 files used to generate this sanitized snapshot. Reviewers should regenerate them rather than treating the snapshot as a signed attestation.
