# Plan 01 · Independent tasks and semantic checks

Study ID `lab-01-oracle-v1`. Frozen before `benchmark/lab/oracle.py` and the new families exist. Governs [Stage 01](../prompts/01-oracle.md) under the [shared contract](../README.md). Upstream: Stage 00 PASS in run `lab-001`.

## Authorship and partitions

Every family, partition and mutant below is **self-authored** by the implementing Kiro session. No second maintainer exists, so no task is independent. Withheld partitions are withheld from participant and compiler inputs by code, not from the author. Partitions are frozen by whole transformation family. The warehouse and import families are public controls retained from the paper.

## Hypotheses and arms

- H1 validity. A straightforward and a differently structured correct implementation both pass every case of every family against the independent oracle (SQLite for the warehouse and work orders, path enumeration over generator edges for both import families).
- H2 sensitivity. Every mutant marked `detected` fails on at least one case with all of its preregistered fields among the differing fields.
- H3 no false pass. On every case where a mutant's output differs canonically from the required answer, the grader returns `fail`. Crashes, timeouts and missing fields are failures and never count as detections.
- H4 adapter. The streaming view adapter equals direct pair enumeration on every analyzed view and reproduces the paper values 25, 36, 63 and 81 of 81 warehouse states and 49 and 64 of 64 import graphs.
- Strong simple baseline. An aggregate grader that compares only counts and numeric totals. Its false passes are reported and do not affect the decision.

## Decision

`PASS` requires H1 to H4, zero overlap between families by participant input and by record set, no empty family and no duplicate case. `FAIL` if a correct alternative fails, the grader false-passes, a failure-mode control is counted as a detection or the adapter disagrees with enumeration. `NEGATIVE` if only H2 misses a designated mutant. A mutant predicted `unobservable` that turns out observable is reported as a failed prediction and does not change the decision when no false pass occurs. Everything is exhaustive over finite synthetic domains, so the results are exact inside each domain and say nothing beyond it. No sampling, exclusion or stopping rule applies beyond one complete attempt.

## Frozen contracts, partitions and mutants

```json
{
  "study_id": "lab-01-oracle-v1",
  "timeout_seconds": 2.0,
  "contracts": {
    "warehouse": {
      "version": "warehouse-ready-v1",
      "scope": "ready rows of warehouse stock at one snapshot for a principal holding stock.read",
      "required_fields": ["ids", "zones"],
      "grouping": "zone, omitting zones with no ready units",
      "identity": "shelf id is a unique string",
      "serialization": "canonical JSON with sorted keys and ids sorted ascending as strings",
      "units": "integer units",
      "invalid_inputs": ["duplicate_identity"],
      "freshness": "one immutable revision",
      "coverage": "complete row set"
    },
    "imports": {
      "version": "imports-dependents-v1",
      "scope": "literal top-level imports among modules m0 to m3 at one revision",
      "required_fields": ["dependents"],
      "grouping": "none",
      "identity": "module file name",
      "serialization": "sorted list of module names excluding m0",
      "units": "none",
      "invalid_inputs": [],
      "freshness": "one immutable revision",
      "coverage": "all four module files"
    },
    "workorders": {
      "version": "workorders-open-overlap-v1",
      "scope": "open work orders whose inclusive start and end dates overlap the inclusive authorized range for a principal holding workorders.read",
      "required_fields": ["ids", "crews", "lead"],
      "grouping": "crew, including every crew with a selected order even when its total is zero",
      "identity": "order id is unique and a duplicate makes the input invalid",
      "serialization": "canonical JSON, ids sorted ascending, lead is the crew with the largest total with ties to the alphabetically first crew and null when nothing is selected",
      "units": "integer hours",
      "invalid_inputs": ["duplicate_identity", "invalid_interval", "negative_hours", "incomplete_coverage", "mixed_revision", "repeated_cursor"],
      "freshness": "every page carries the same immutable revision",
      "coverage": "pages chain from cursor start through next values to a final page whose next is null"
    },
    "renames": {
      "version": "renames-dependents-v1",
      "scope": "static imports among files present in package pkg at one revision after an optional target rename",
      "required_fields": ["dependents", "unresolved"],
      "grouping": "none",
      "identity": "a module is identified by its file name, never by a local alias",
      "serialization": "sorted lists, unresolved entries formatted importer:pkg.name",
      "units": "none",
      "invalid_inputs": [],
      "freshness": "one immutable revision",
      "coverage": "every file in the package listing"
    }
  },
  "partitions": {
    "warehouse": {"public_control": ["exhaustive"]},
    "imports": {"public_control": ["masks"]},
    "workorders": {"development": ["calendar", "closed_mix", "invalid"], "withheld": ["year_end", "inserted", "paging"]},
    "renames": {"development": ["literal", "aliases"], "withheld": ["renamed", "alias_rename"]}
  },
  "expected_cases": {
    "warehouse.exhaustive": 81, "imports.masks": 64,
    "workorders.calendar": 1000, "workorders.closed_mix": 100, "workorders.invalid": 30,
    "workorders.year_end": 1000, "workorders.inserted": 100, "workorders.paging": 400,
    "renames.literal": 24, "renames.aliases": 105, "renames.renamed": 120, "renames.alias_rename": 60
  },
  "mutants": {
    "warehouse": {
      "ready_ignored": {"kind": "predicate", "fields": ["ids"], "expect": "detected"},
      "zone_flipped": {"kind": "group_allocation", "fields": ["zones"], "expect": "detected"},
      "zero_zone_kept": {"kind": "absent_versus_zero", "fields": ["zones"], "expect": "detected"},
      "numeric_id_sort": {"kind": "ordering", "fields": ["ids"], "expect": "unobservable"},
      "cancelling_pair": {"kind": "composed", "fields": ["ids"], "expect": "detected"}
    },
    "imports": {
      "direct_only": {"kind": "transitivity", "fields": ["dependents"], "expect": "detected"},
      "includes_target": {"kind": "attribution", "fields": ["dependents"], "expect": "detected"},
      "reversed_edges": {"kind": "direction", "fields": ["dependents"], "expect": "detected"},
      "traversal_order": {"kind": "ordering", "fields": ["dependents"], "expect": "detected"}
    },
    "workorders": {
      "status_ignored": {"kind": "predicate", "fields": ["ids"], "expect": "detected"},
      "exclusive_start": {"kind": "date_inclusivity", "fields": ["ids"], "expect": "detected"},
      "exclusive_end": {"kind": "date_inclusivity", "fields": ["ids"], "expect": "detected"},
      "crew_by_position": {"kind": "group_allocation", "fields": ["crews"], "expect": "detected"},
      "zero_hours_dropped": {"kind": "attribution", "fields": ["ids"], "expect": "detected"},
      "source_order_ids": {"kind": "ordering", "fields": ["ids"], "expect": "detected"},
      "lead_tie_last": {"kind": "ties", "fields": ["lead"], "expect": "detected"},
      "first_page_only": {"kind": "continuation", "fields": ["ids"], "expect": "detected"},
      "mixed_revision_accepted": {"kind": "revision", "fields": ["error"], "expect": "detected"},
      "duplicate_kept": {"kind": "error_envelope", "fields": ["error"], "expect": "detected"},
      "cancelling_pair": {"kind": "composed", "fields": ["ids"], "expect": "detected"},
      "huge_hours_rejected": {"kind": "unobservable_control", "fields": ["error"], "expect": "unobservable"},
      "crash_on_empty": {"kind": "failure_control", "fields": [], "expect": "crash"},
      "slow_year_end": {"kind": "failure_control", "fields": [], "expect": "timeout"},
      "lead_missing": {"kind": "failure_control", "fields": [], "expect": "missing"}
    },
    "renames": {
      "alias_name_resolution": {"kind": "alias", "fields": ["dependents"], "expect": "detected"},
      "old_name_is_target": {"kind": "rename", "fields": ["unresolved"], "expect": "detected"},
      "unresolved_dropped": {"kind": "coverage", "fields": ["unresolved"], "expect": "detected"},
      "direct_only": {"kind": "transitivity", "fields": ["dependents"], "expect": "detected"},
      "from_import_ignored": {"kind": "syntax", "fields": ["dependents"], "expect": "detected"}
    }
  },
  "paper_adapter_values": {
    "warehouse.contributors": 25, "warehouse.per_zone": 36, "warehouse.ids_total": 63,
    "warehouse.summary": 81, "imports.direct_importers": 49, "imports.dependents": 64
  }
}
```

## Family construction

- Work orders. Ranges are inclusive. Five interval positions per order: before, touching the range start, inside, touching the range end and after. `calendar` uses orders W1 to W3 (crews A, B, A) and hours 0 or 2 over 2026-12-01 to 2026-12-07 in ID order. `closed_mix` fixes C2 closed. `invalid` holds ten cases each of a duplicate ID, an end before its start and negative hours. `year_end` uses Y1 to Y3 with hours 0 or 3 over 2026-12-30 to 2027-01-02 in reverse ID order. `inserted` fixes N3 at zero hours and prepends a qualifying N0. `paging` uses P1 to P4 in two pages delivered complete, without the last page, with mixed revisions or with a repeated cursor.
- Renames. Each family has its own module names and one import per importer. `literal` uses plain imports. `aliases` adds aliased and member imports and an alias that binds an earlier module to the target's name. `renamed` and `alias_rename` rename the target and keep some imports of the old name, which must be reported as unresolved.
- Participant inputs contain the query and delivery only. Case IDs, family names, partitions and answers stay with the evaluator.
