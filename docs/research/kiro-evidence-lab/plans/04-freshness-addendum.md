# Plan 04 addendum · Frozen cost-aware parameters

Dated 2026-12-13, committed after [plan 04](04-freshness.md) and before any evaluation of the new `callers` family or the visible controls. The values come from `benchmark.lab.freshness.estimate_parameters` run on the 10-transition development split only (callers at sizes 48 and 192). `p` is the fraction of development transitions with a material contribution change. `m` is the mean position of the first material change as a fraction of the feed length among those transitions. `c` is the plan's materialization reads per feed image.

With these values the cost-aware arm validates only when `F * 1.658333 < 0.4 * S`, that is when the advertised feed is below about 24.1% of the scan.

```json
{"parameters": {"p": 0.6, "m": 0.430556, "c": 1}}
```
