# Plan 13 · Paired pilot rehearsal and live gate

Plan ID `lab-13-pilot-v1`, machine-readable in [13-pilot.json](13-pilot.json). Frozen before `benchmark/lab/pilot.py` exists. Governs [Stage 13](../prompts/13-pilot.md). This run is an offline rehearsal. Live dispatch is `NOT RUN`.

Eight single-turn sessions, one per arm per block P01 to P04, randomized within each pair with `random.Random(1301)`, plus a positive canary and a reversed-range control. P01 and P02 are two warehouse states in one bounded-observation collision class. P03 adds a previously excluded entrant after a revision. P04 is a large irrelevant update with a complete feed. One deterministic scripted reader serves both arms, reads the first response, uses the authorized fallback only on incomplete or stale evidence and abstains while obligations remain. Grades come from the Stage 01 warehouse oracle and the receipt trace, never from the participant.

The primary endpoint per family is accepted assignments over assigned sessions, with the paired difference and both discordant counts. A family is recommended for a larger test only if the candidate keeps accepted behavior and uses strictly fewer full reads (P01, P02) or inspected images plus scan rows (P03, P04). The protocol passes only with a passing canary, a rejected invalid-range control with no data receipt, all ten dispositions accounted, no false completeness or stale acceptance, no candidate-only loss and full request-to-receipt correlation for every claimed success. A protocol failure is `FAIL`. A quality or efficiency miss with a passing protocol is `NEGATIVE`. No outcome establishes adoption. No automatic retries. At most two operator-approved recovery turns. Ambiguous dispatch is never retried.

```json
{"plan_file": "docs/research/kiro-evidence-lab/plans/13-pilot.json", "sessions": 8, "controls": 2, "seed": 1301}
```
