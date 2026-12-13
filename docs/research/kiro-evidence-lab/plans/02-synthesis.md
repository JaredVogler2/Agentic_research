# Plan 02 · Compile and test compact MCP results

Study ID `lab-02-synthesis-v1`. Frozen before `benchmark/lab/synthesis.py` exists. Governs [Stage 02](../prompts/02-synthesis.md). Upstream: Stage 01 PASS in run `lab-001`, which froze the work-order development and withheld partitions.

## Question, arms and baseline

Can a compiler select a smaller one-call result from authorized source fields, decode every required field with registered rules and keep full correctness on a family it never saw? Arms share the same server-side validation of scope, authorization, coverage, identity and revision, and the same metadata envelope:

- `rows`. Every authorized source row. The reader computes the answer.
- `summary`. The plain domain summary `{ids, crews, lead}`. This is the strong simple baseline.
- `truncated`. The first two authorized rows and a `truncated` flag. The reader abstains when truncated.
- `compiled`. The selected field subset with its certificate, decoded by registered rules only.

## Frozen parameters

```json
{
  "study_id": "lab-02-synthesis-v1",
  "byte_boundary": "compact canonical JSON of the payload object only: sorted keys, no whitespace, UTF-8, excluding envelope metadata, JSON-RPC framing, the text duplicate and request bodies",
  "workload_weights": "uniform over development assignments whose required answer is not an error",
  "tie_rule": "minimum total payload bytes, then lexicographic sorted field tuple",
  "field_budget": 12,
  "greedy_depth": 6,
  "truncation_rows": 2,
  "text_cap_bytes": 256,
  "vocabulary": {
    "warehouse": ["count", "east", "ids", "total", "west", "zones"],
    "imports": ["dependents", "direct_importers", "edge_count", "graph"],
    "workorders": ["a_total", "b_total", "count", "crew_counts", "crew_ids", "crews", "ids", "lead", "total"]
  },
  "decoder_rules": {
    "warehouse": {"ids": [["ids", ["ids"]]],
                  "zones": [["zones", ["zones"]], ["east_west_positive", ["east", "west"]],
                            ["east_total_positive", ["east", "total"]], ["west_total_positive", ["total", "west"]]]},
    "imports": {"dependents": [["dependents", ["dependents"]], ["graph_closure", ["graph"]]]},
    "workorders": {"ids": [["ids", ["ids"]], ["flatten_crew_ids", ["crew_ids"]]],
                   "crews": [["crews", ["crews"]], ["scalar_totals_by_member_ids", ["a_total", "b_total", "crew_ids"]],
                             ["scalar_totals_by_member_counts", ["a_total", "b_total", "crew_counts"]]],
                   "lead": [["lead", ["lead"]], ["argmax_crews", []]]}
  },
  "assumptions": {
    "east_west_positive": "every ready quantity is positive, so a zero zone sum means the zone is absent",
    "east_total_positive": "as east_west_positive, deriving west as total minus east",
    "west_total_positive": "as east_west_positive, deriving east as total minus west",
    "graph_closure": "the graph lists every literal import of every module",
    "scalar_totals_by_member_ids": "the crew set is exactly A and B",
    "scalar_totals_by_member_counts": "the crew set is exactly A and B",
    "argmax_crews": "the contract defines lead as the largest crew total with ties to the alphabetically first crew and null when empty"
  },
  "optimizer_inputs": {"workorders": ["calendar", "closed_mix", "invalid"]},
  "fresh_family": {"workorders": ["year_end", "inserted", "paging"]},
  "controls": {
    "warehouse_subsets": 64, "warehouse_sufficient": 24, "warehouse_selected": ["east", "ids", "west"],
    "warehouse_minimum_bytes": 3052, "warehouse_decoded": 81,
    "imports_direct_importers_witness": [1, 9], "imports_dependents_mixed": 0
  },
  "negative_claims": [
    "omitted_field", "zero_group_dropped", "renamed_column", "stale_certificate", "unauthorized_principal",
    "out_of_scope_contract", "failed_tool", "contradictory_text", "capped_text_altered_metadata", "wrong_snapshot_type"
  ],
  "valid_variants": ["shuffled_keys", "capped_text_valid"],
  "routes": ["direct", "proxy"]
}
```

## Metrics and decision

Primary metric: total payload bytes over all fresh-family assignments. Secondary, reported separately: complete wire bytes of every tools/call response line on direct and proxied stdio, round trips, setup calls counted apart from task calls, accepted assignments and abstentions. Correctness is judged by the Stage 01 oracle, never by the server or decoder. Quality floor: the compiled arm answers at least as many fresh assignments correctly as the summary, the warehouse and import controls reproduce exactly, every negative claim is rejected, every valid variant is accepted and every injected transport fault is detected on both routes.

`PASS` advances only with zero lost correctness against the summary and strictly fewer primary-metric bytes on the fresh family. `NEGATIVE` if the floor holds for controls but the compiled arm loses correctness or saves no bytes, or if no candidate passes and the compiler returns `unsupported`. `FAIL` if a control breaks, a negative claim is accepted or a transport fault goes undetected. Exhaustive search is used whenever the vocabulary is within the field budget. The greedy search is scored separately, labeled heuristic and never called minimal. One complete attempt, deterministic, no sampling. All tasks are self-authored and the author could read the fresh family. Only the code path to the optimizer withholds it.
