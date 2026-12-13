# 12 · Can another agent preserve the behavior of a Kiro spec?

## Build

Work from the repository root. Keep the lab offline, with live budget zero. Verify input digests and commit a local preregistration under `docs/research/kiro-evidence-lab/plans/` before any comparison. Use standard-library runtime code and pytest.

Follow the [shared contract](../README.md). Implement `benchmark/lab/handoff.py`, register `handoff` and add `tests/test_lab_handoff.py`. Consume the public Stage 10 graph, Stage 09 packet restrictions and Stage 11 resource controls. Reuse ACP correlation, freshness checks and claim verification. Run scripted local receivers only. Leave Kiro and any second coding agent disabled unless a separate live plan and operator authorization cover them.

Test whether a portable obligation packet preserves interactions at lower delivery overhead than the complete native-style spec. Compare representations within receiver. Before generating results, commit the baseline, task families, grading boundary, allocation seed, budget, quality margin and decision rule. Choose a primary outcome of complete public-interface behavior per assigned task. Keep formatting success separate.

1. Prepare a full requirements, design and tasks bundle and a portable Markdown plus versioned JSON packet. Include immutable source and revision digests, rule IDs, triggers, units, scope, expected behavior, dependencies, unresolved ambiguities, authorized evidence handles and acceptance commands. Keep private answers, agent identities, hidden tests and process-specific paths out of the packet. Validate a round trip against the same public facts. Reject unknown versions, dangling dependencies, contradictory units, missing required rules and stale or foreign handles before dispatch.
2. Use two scripted adapters with different supported capabilities and cross each with both formats. Hold the initial repository, visible facts, tool permissions, final evaluator and recovery allowance constant. Start each receiver from a clean copy without the previous solution. Record dispatch, acknowledgement, parsed obligations, clarification, patch, retries and terminal status independently. Reconcile interrupted dispatch before resume. A missing second agent stays unmeasured even when both mocks pass.
3. Include the original endpoint and attribution interaction and a new coding family. For instance, two Python modules may import the same dependency through both direct and transitive paths. Require the exact sorted set of impacted modules after an edit, excluding duplicates and the edited module. Include a case where components pass separately but their composition double-counts a dependent. Use independent black-box tests at the same public interface for both formats. Include two correct implementations, a wrong one and a case where clarification is the required action.
4. Run equivalent reordering and renaming controls. Delete one edge, alter a boundary and expire a handle individually. Separate packet rejection from a valid packet misunderstood by the receiver. Test a successful acknowledgement followed by a wrong patch, a dropped response, a failed launch, a timeout with a partial patch and a reviewer disagreement. Keep every assigned case in the denominator and every retry in the ledger. Freeze the hidden evaluator before testing the held-out family.

## Test and write back

For this finite replay require no packet-only loss of accepted behavior within either receiver, no false completions and a strict reduction in transmitted bytes at equal recovery limits. A tie or missing pair gives no efficiency win.

```sh
python3 -m pytest -q -rs tests/test_lab_handoff.py
python3 -m benchmark.lab handoff --run-root "$LAB_RUN"
```

Write `$LAB_RUN/12-handoff/summary.json` and `$LAB_RUN/12-handoff/EVIDENCE.md` using the shared schema with a linked packet manifest, dispatch ledger and blinded grades. Give assignment counts, receipt and parse success, complete acceptance, missing obligations, interaction defects, clarifications and repairs per cell. Report the paired packet-minus-full difference within each receiver and the difference between those differences only for matched cells. Avoid pooling unsupported tasks into an apparent receiver advantage. Count packet preparation, transmission, reload and repair work. Show any amortization assumption and preserve missing cost fields. A delivered packet with a wrong interaction fails behavioral compatibility.

Export the frozen four-cell plan and explicit receiver prerequisites as an optional extension beyond Stage 13 and denominators for Stage 14. Record tests, unsupported capabilities and a minimized failing example. Label simulated findings as harness diagnostics. No claims about cross-agent performance follow without two observed model-driven receivers.

Record inputs, digests, decisions, limitations and the next command `python3 -m benchmark.lab pilot --run-root "$LAB_RUN"` for [Stage 13](13-pilot.md). Label live work `NOT RUN` with missing prerequisites. Keep local records private. Only `python3 -m benchmark.evidence publish` may publish supported results. Any additional live comparison requires a separate plan beyond the default Stage 13 rehearsal.
