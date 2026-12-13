# Kiro evidence-preserving tools validation report

## Scope and verdict

Status: **PASS**. Mode: `offline-scripted-public-validation`.

Strongest conclusion: the local deterministic evidence establishes concrete information-loss, verification, transport and metering behavior on the pinned synthetic fixture. It does **not** establish lower Kiro credits or production coding-agent quality.

Adoption decision: **ANOTHER EXPERIMENT**. retain the simpler domain summary and exact view as trial arms; do not claim Kiro savings without confirmatory live evidence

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
- Descriptive acceptance difference: 14.285714285714285 percentage points.
- Paired discordance: treatment-only 1, baseline-only 0.
- Credit cost ratio: unavailable. Uncertainty interval: unavailable because there is one synthetic repository/fixture.

This public scripted diagnostic cannot support a promotion decision.

## Behavioral grading

- ACP queries: 25 graded; 19 semantically correct; 14 with correct attribution; 8 grouping checks passed (13 without a grouping check, including errors and partial answers); 19 complete-coverage results; 6 freshness confirmations; 5 correct structured errors.
- SQL queries: 6 graded, 5 semantically correct, 5 with correct row attribution and 6 matching snapshot labels. Grouping and page coverage unavailable.
- Reviews: 6 graded; 2 seeded findings recalled; 0 false findings; 2 correct citation outcomes.
- Patches: 15 graded; 8 protected public-interface test passes; 9 diff-only reviewer accepts; 3 reviews pending.
- Participants marked 45 outputs complete (86.5% of assignments), including stopped patches. Graders rejected 10 of these. Verification declarations and their error rate are unavailable.

## Operational diagnostics

- Assigned cache-state strata (cache behavior itself was not observed): `{"cold": {"accepted": 22, "assigned": 27}, "warm": {"accepted": 13, "assigned": 25}}`.
- Assignment-order outcomes: `{"1": {"accepted": 9, "assigned": 14}, "2": {"accepted": 9, "assigned": 14}, "3": {"accepted": 8, "assigned": 14}, "4": {"accepted": 4, "assigned": 5}, "5": {"accepted": 5, "assigned": 5}}`.
- Models: `['scripted-participant-v1']`; surfaces: `['offline-local']`; runtime drift observed: `False`.
- Expansions: 1 assignments (1.9%); retries: 3; retry chains: 2 accepted and 0 introduced errors.
- Scripted per-assignment calls median/p90: 1.0/2; recovery reads: 0.0/0; visible characters: 773.0/1009.
- Test and scripted reviewer agreement: 6 of 9 observed decisions; accounting coverage by outcome remains in machine-readable `summary.json`.

## Controller and handoff

The scripted active controller rescued `missing-page-rescue, beneficial-review, cheaper-expansion, stale-handle-new-row, missing-receipt` and spoiled `harmful-review`. These are deterministic harness cases, not causal estimates.

All four scripted receiver/format cells delivered their packets and failed the hidden composition check. Live Kiro and second-agent receiver comparisons were not run.

## Prespecified gate status

The paper's quality, credit-ratio, human-review and zero-error thresholds are illustrative. The offline trial manifest did not freeze them as confirmatory gates. Every confirmatory gate is therefore **UNAVAILABLE**, not failed or passed.

## Hypothesis decisions

- **evidence preserving view:** SUPPORTED LOCALLY. deterministic counterexamples, independent oracle, direct/proxied MCP transport and exact projection
- **lower kiro credits per acceptance:** UNMEASURED. zero assignments have attributable Kiro credit coverage
- **controller improves accepted work:** SCRIPTED HARNESS ONLY. offline replay contains both rescues and a spoiled correct result; no randomized live cohort
- **compact spec transfers better:** UNMEASURED. all four receiver/format cells are scripted and live receivers were unavailable
- **adoption:** ANOTHER EXPERIMENT. retain the simpler domain summary and exact view as trial arms; do not claim Kiro savings without confirmatory live evidence

## Limitations

- Elapsed seconds and call counts are placeholders. All assignment outcomes are scripted public-fixture diagnostics, not Kiro performance measurements.
- No Kiro credits, provider charges, cache accounting or active human minutes were observed.
- One synthetic fixture and repeated transformations do not estimate production risk or between-repository uncertainty.
- Pending staff reviews remain unknown and are shown as acceptance ranges.
- Live Kiro, second-agent and confirmatory held-out comparisons were not run.

## Rebuild inputs

- `assignments.json`: `fb08e0ab10da4320ef98d8fb9933961af18f11b6fd569942154605441df057d2`
- `attempts.jsonl`: `4f53c84a651998b420b86eb283680fe8dbe2a256946f305956666cf4392142fd`
- `grades.jsonl`: `25a58565375ab9e6e642bc3f1bb10c6828a86dc46c296b11f03a7a379ed8d910`
- `manifest.json`: `f3c82b31fccee03e861a7539578afefb343bcd8d60c1d1d8b0f4015c81b7ad91`
- `summary.json`: `4ab81422e1dc5cd509abf9d4843ac9b755f63693b3787a6ee631d318e2e1deba`
