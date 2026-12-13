# Independent review of PR 4

Reviewed 2026-12-13. Line references throughout the review and its audit appendices refer to 8984fca. GitHub reported merged at acbec55. No newer PR commits, and `git diff 8984fca acbec55` is empty. Full histories cloned. Audit protocol ddcd76f. Treat every PASS as local to its stated boundary.

## Reproduction (deterministic offline)

Run the [baseline recipe](README.md) with Python 3.12.14 and pytest 9.2.0. Expected the published files byte for byte. All nine commands and publish returned PASS. `git diff --exit-code -- docs/research/validation-results` returned 0. Stage 07 SHA-256 from `sha256sum "$RUN"/07-trial/*.json*`, all five equal the publication.

~~~
fb08e0ab10da4320ef98d8fb9933961af18f11b6fd569942154605441df057d2  assignments.json
9f6951b7d37b74921abccaef539f9e2e74d226c7478c61931754a9f39b85f2df  attempts.jsonl
4696d6f615a918fa6f5ca0ce717dafd1847d48a873716518bd41107a74ff8b25  grades.jsonl
7f943bfb6aff2f462773626be6ef413d800721d03eb1b45996e9d6d98ade84bd  manifest.json
fbe095cf3a800b1fe5def2f94dd8c9ff0ead05ccf3a2468957c084737583972d  summary.json
~~~

Appendix A reproduced case counts 1/3/2/1/1 and 12.25 versus 11.5. For caps 1/2/3/4/6/8/10/12 the identical-view counts among 18 answer changes were 18/15/12/8/6/2/1/0. Projection 109 characters. Direct text 4142 versus 829 after page clamp with truncated false. Rename, transfer, enter and irrelevant invariance vectors matched. These are local Python calls. Stage 03 separately exercises direct MCP. Initial pytest in a socket-restricted sandbox failed at tests/proxy/test_proxy.py:336 (101 passed, one skip). With loopback permitted, 102 passed and one PowerShell skip as claimed. PowerShell installer NOT RUN, pwsh unavailable.

## High findings in controller and reporting

* C1. Scripted. benchmark/evidence/controller.py:29-62,115-164. Run `python3 -m pytest -q tests/test_controller_review.py` against the original. Expected each action affordable with positive optional gain and matching scope. Stale with zero budget re-queries, a four-credit review is priced at two (net +0.5 instead of -1.5), negative alternative can win and fixed arms can spend with unknown or depleted budget. Enforce finite nonnegative inputs, scope and action costs on all paths. No real spending path here.
* C2. Scripted. Same test, controller.py:107-187. Expect shadow blind to outcome, actual allocation probabilities, no unresolved acceptances and nearest-rank p95. Shadow reads pre_grade, ten deterministic rows claim fractional probabilities, active counts both inconclusive metering and duplicate retry accepted and unresolved (9/15 accepted), tail index floors. Separate duplicate attempts, use observed evidence, record deterministic probabilities and a distinct seeded draw, exclude unresolved work from numerator, use ceiling. Handoff lines 191-226 share the requirements object and set all four composition failures by literal. No packet consumer, duration or interaction test was measured.
* R1. Scripted. trial.py:356-431,509 and report.py:195-250,308-309,954-966. Expect verification evidence and observed review decisions. Inspect `grades.jsonl` and `attempts.jsonl` via the metrics regression below. Complete plus artifact becomes verified regardless of checks, including three timeouts. 10/45 is rejection conditional on that flag, 45/52 is flag prevalence. Three unanswered and three failed starts inflate apparent agreement to 12/15 from six agreements among nine observed paired decisions. Freshness defaults true outside the stale case, SQL grouping mirrors overall equality without a group field, supplied wrong ACP groups can pass. Count only observable checks, require supplied groups correct and separate claims from verification.
