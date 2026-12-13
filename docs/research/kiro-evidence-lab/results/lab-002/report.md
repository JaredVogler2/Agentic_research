# Kiro evidence lab results, run `lab-002`

Offline synthetic study rebuilt by analysis `lab-14-analysis-v1` at revision `7ad336cbdb146fdbbcfa0d251f91405229eb1467`. Live Kiro sessions, providers, second agents and human review were NOT RUN. Nothing here justifies rollout.

## Decisions by technique

| Stage | Technique | Decision | Evidence | Metric | Value | Comparison | Gate |
|---|---|---|---|---|---:|---|---|
| 00-bootstrap | Strict evidence reader and bundle verification | PASS (passed the local floor; eligible for a next independent experiment) | deterministic offline | summary mutations refused | 20 / 20 | baseline refused 1 | paper replay identical and every mutation refused |
| 01-oracle | Typed oracles and field-level grader | PASS (passed the local floor; eligible for a next independent experiment) | deterministic offline | designated mutants detected | 24 / 24 | aggregate baseline false passes 3788 | all designated mutants detected with zero grader false passes |
| 02-synthesis | Exhaustive sufficient-field response synthesis | PASS (passed the local floor; eligible for a next independent experiment) | deterministic offline | withheld answers correct (compiled view) | 1500 / 1500 | payload bytes saved 13264, wire bytes saved -238673 | no lost correctness and fewer payload bytes than the summary |
| 03-expansion | Premise-checked conditional expansion with handles | NEGATIVE (observed failure of the preregistered advance rule; keep the simple default) | direct MCP | premise-checked bytes against plain summary bytes | 132981 / 69901 | break-even -498 bytes per expansion, measured 873 | safe and cheaper than the plain summary |
| 04-freshness | Membership check for cached-answer reuse | NEGATIVE (observed failure of the preregistered advance rule; keep the simple default) | deterministic offline | logical reads, membership against revision refresh | 8864 / 9022 | membership materialized 2562 feed rows | zero stale reuse and fewer reads than every safe baseline including materialization |
| 05-acp | Instrumented ACP client with receipt verification | PASS (passed the local floor; eligible for a next independent experiment) | scripted | scenario dispositions reached | 26 / 26 | earlier canary rule wrongly accepted 6 | every scripted scenario reaches its required disposition |
| 06-claims | Claim gate bound to fresh complete receipts | PASS (passed the local floor; eligible for a next independent experiment) | deterministic offline | false exports among invalid submissions | 0 / 14 | checklist false exports 10 of 14 | zero false exports and zero false holds |
| 07-compaction | Obligation ledger across compaction | PASS (passed the local floor; eligible for a next independent experiment) | simulated | forced traces fully recovered | 15 / 15 | checklist recovered 9 | no silent closure, leak or stale use |
| 08-routing | Revised tool descriptions for routing | PASS (passed the local floor; eligible for a next independent experiment) | deterministic offline | first correct dispatch, held-out callable | 6 / 6 | original catalog 3 of 6 | more first correct dispatches than the original catalog with no forbidden dispatch |
| 09-delegation | Evidence-conditioned stop, expand or delegate | PASS (passed the local floor; eligible for a next independent experiment) | scripted | held-out accepted | 18 / 24 | single worker 12 of 24 | more accepted work than the single worker with zero unsupported certifications |
| 10-specs | EARS interaction tests | PASS (passed the local floor; eligible for a next independent experiment) | deterministic offline | interaction mutants detected | 4 / 4 | single-rule suite 0 | detect interaction mutants missed by single-rule tests with zero false rejections |
| 11-context | Resource omission tests for session context | NEGATIVE (observed failure of the preregistered advance rule; keep the simple default) | deterministic offline | held-out tasks lost against the unchanged configuration | 2 / 6 | proposed set equals the hand-scoped role | a smaller set than the hand-scoped role with no new held-out failure |
| 12-handoff | Portable obligation packet | NEGATIVE (observed failure of the preregistered advance rule; keep the simple default) | scripted | packet bytes against full bundle bytes | 4842 / 3082 | packet-only loss no | no packet-only loss and fewer bytes than the bundle |
| 13-pilot | Paired pilot protocol rehearsal | NEGATIVE (observed failure of the preregistered advance rule; keep the simple default) | scripted | protocol gates passed | 7 / 7 | families recommended 0 of 2 | all protocol gates pass and each family advances only when strictly cheaper with no discordance |

## Stage 13 paired rehearsal

Status NEGATIVE. Controls: positive control accepted, invalid control accepted, outside task denominators. Accepted at the first attempt 8, at the terminal attempt 8. Pending bounds 8 to 8 of 8 tasks.

| Family | Arm | Accepted / assigned | Calls | Full reads | Bounded reads | Images | Scan rows |
|---|---|---:|---:|---:|---:|---:|---:|
| projection | baseline | 2 / 2 | 2 | 2 | 0 | 0 | 8 |
| projection | candidate | 2 / 2 | 4 | 2 | 2 | 0 | 8 |
| freshness | baseline | 2 / 2 | 2 | 2 | 0 | 0 | 128 |
| freshness | candidate | 2 / 2 | 2 | 1 | 0 | 146 | 32 |

| Family | Cost measure | Baseline | Candidate | Paired difference (pp) | Baseline only | Candidate only | Graded pairs | Recommended |
|---|---|---:|---:|---:|---:|---:|---:|---|
| projection | full_reads | 2 | 2 | +0.0 | 0 | 0 | 2 | no |
| freshness | images_plus_scan_rows | 128 | 178 | +0.0 | 0 | 0 | 2 | no |

Protocol gates: correlation pass, dispositions pass, invalid_range pass, no_candidate_only_loss pass, no_false_completeness pass, no_stale_acceptance pass, positive_canary pass.

## Accounting

| Cohort | Assignments | Accepted | Fully metered | Covered acceptances | Credits per acceptance |
|---|---:|---:|---:|---:|---|
| control | 2 | 2 | 0 | 0 | undefined |
| freshness/baseline | 2 | 2 | 0 | 0 | undefined |
| freshness/candidate | 2 | 2 | 0 | 0 | undefined |
| projection/baseline | 2 | 2 | 0 | 0 | undefined |
| projection/candidate | 2 | 2 | 0 | 0 | undefined |

No attributable credits exist, so every credit field is null with reason `offline` and savings are inconclusive. A simulated meter, kept separate, recorded 10 simulated-credits (2 for controls, 8 for tasks).

## Withheld data

Prompts, traces, MCP payloads, receipts, workspace names and usage identifiers are never published. No live rows exist to suppress. Simulated usage never appears in the credits field. Rows carry `verified` null because scripted correlation is a simulation. Full reads, bounded reads, scan rows and the technique table cannot be reconstructed from the released rows. Paired accepted counts, calls and images can.

## Uncertainty

Exact finite counts for exhaustive synthetic domains. The four pilot pairs are reported as descriptive paired tables. Variants of one fixture are dependent. No interval or between-repository claim is made.

## Reproduce

```sh
python3 -m pytest -q -rs tests/test_lab_pilot.py tests/test_lab_analysis.py
python3 -m benchmark.lab verify --run-root "$LAB_RUN"
python3 -m benchmark.lab analysis --run-root "$LAB_RUN"
python3 -m benchmark.evidence publish --lab-run-root "$LAB_RUN" --out docs/research/kiro-evidence-lab/results
```

## Study revisions

Pilot plan commit `7985c4b5203828ef5cff94b9e7035e2f5bec3c18`, SHA-256 `7721926e52b8fe12d01edcb973f270a82668a6d4478713b27f3d34720fb4b0b1`. Historical paper revision `b8a67ace4a2f7945448a6043bb35df641b88977d`.

| Stage | Recorded revision |
|---|---|
| 00-bootstrap | `71bdec409640c991617a81b527e953d6bbd49118` |
| 01-oracle | `71bdec409640c991617a81b527e953d6bbd49118` |
| 02-synthesis | `71bdec409640c991617a81b527e953d6bbd49118` |
| 03-expansion | `71bdec409640c991617a81b527e953d6bbd49118` |
| 04-freshness | `71bdec409640c991617a81b527e953d6bbd49118` |
| 05-acp | `4af3751c7a91a04a20d39d7aec2b823f9d01b556` |
| 06-claims | `3856e0b0702a4311f68dd90168c17cca18c5d9ae` |
| 07-compaction | `1d5d95789d63bc178cef2dad5286f38c1eae703d` |
| 08-routing | `267f715e5b0bec6cb9c15bebdcbd9fdecdb2d475` |
| 09-delegation | `76c4a629be2c4cb6d51fa1725735065fdbeeb87b` |
| 10-specs | `0da65d7348c41c0d1550a751a1233d8bd7bc9665` |
| 11-context | `a89a9bafe9ef5eab411aa0ddb321ef53a38e7661` |
| 12-handoff | `52df7a391b84dcb372847ff806f0e29ba65baa67` |
| 13-pilot | `74ca6d57624e27f6cd1601f5ac706ac7bab6ba94` |

## Next experiment

Run the same frozen eight-session design with a real signed-in Kiro participant only after an operator supplies a positive budget, an approved executable, a model pin, an isolated attributable usage source, an enforceable per-turn credit bound and operating-system isolation of the participant. Use an evaluator-controlled split with no repository or transformation-family overlap.

## Limitations

- Every result comes from self-authored synthetic fixtures run offline. No Kiro session, model or provider ran.
- Pilot sessions used one deterministic scripted reader, so both arms of a pair received identical reasoning.
- Receipt correlation in scripted sessions is a simulation of verification, so verified is null in every row.
- Usage in the pilot came from a simulated meter. It is reported separately and never as credits.
- Counts are exact for finite synthetic domains. Variants of one fixture are dependent. No interval is claimed.
- The trusted index is local state. It detects later edits but cannot prove remote authenticity.
- No result here establishes adoption, a production error bound or a causal cost reduction.
