#!/usr/bin/env python3
"""Summarize benchmark results per variant. Stdlib only.

Reads a results CSV (schema: benchmark/results.template.csv) and optional proxy
--stats-file JSONL files named in the proxy_stats_file column. Prints medians
and ranges of what was recorded. Empty cells are reported as missing, never
filled in or estimated.
"""
import argparse
import csv
import json
import os
import statistics
import sys
from collections import OrderedDict

METRICS = ["credits_used", "context_pct_end", "tool_calls", "wall_seconds",
           "score_seeded_found", "score_false_positives", "score_citations", "score_summary"]
MIN_N_FOR_COMPARISON = 5


def num(v):
    v = (v or "").strip()
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        return None


def load_proxy(path):
    raw = ret = calls = 0
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            raw += int(d.get("raw_chars", 0))
            ret += int(d.get("returned_chars", 0))
            calls += 1
    return raw, ret, calls


def summarize(rows, base_dir="."):
    out = OrderedDict()
    for r in rows:
        v = r.get("variant", "").strip() or "(no variant)"
        g = out.setdefault(v, {"runs": 0, "vals": {m: [] for m in METRICS}, "missing": {m: 0 for m in METRICS},
                               "proxy_raw": [], "proxy_ret": [], "proxy_missing": 0, "proxy_errors": []})
        g["runs"] += 1
        for m in METRICS:
            x = num(r.get(m))
            if x is None:
                g["missing"][m] += 1
            else:
                g["vals"][m].append(x)
        p = (r.get("proxy_stats_file") or "").strip()
        if not p:
            g["proxy_missing"] += 1
            continue
        path = p if os.path.isabs(p) else os.path.join(base_dir, p)
        try:
            raw, ret, _ = load_proxy(path)
            g["proxy_raw"].append(raw)
            g["proxy_ret"].append(ret)
        except OSError as exc:
            g["proxy_missing"] += 1
            g["proxy_errors"].append("%s: %s" % (p, exc.strerror))
    return out


def fmt(vals):
    if not vals:
        return "n/a (no data)"
    med = statistics.median(vals)
    return "median %g, range %g to %g, n=%d" % (med, min(vals), max(vals), len(vals))


def report(summary):
    lines = []
    for v, g in summary.items():
        lines.append("Variant %s: %d runs" % (v, g["runs"]))
        for m in METRICS:
            note = ""
            if g["missing"][m]:
                note = "  [MISSING in %d of %d runs]" % (g["missing"][m], g["runs"])
            lines.append("  %-22s %s%s" % (m, fmt(g["vals"][m]), note))
        lines.append("  %-22s %s" % ("proxy_raw_chars", fmt(g["proxy_raw"])))
        lines.append("  %-22s %s" % ("proxy_returned_chars", fmt(g["proxy_ret"])))
        if g["proxy_missing"]:
            lines.append("  proxy stats missing or unreadable in %d runs" % g["proxy_missing"])
        for e in g["proxy_errors"]:
            lines.append("    " + e)
        if g["runs"] < MIN_N_FOR_COMPARISON:
            lines.append("  NOTE: n=%d is below %d. Report ranges only; make no significance claims." % (g["runs"], MIN_N_FOR_COMPARISON))
        lines.append("")
    if not summary:
        lines.append("No rows in results file. Nothing to summarize.")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv_file")
    args = ap.parse_args(argv)
    with open(args.csv_file, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    print(report(summarize(rows, os.path.dirname(os.path.abspath(args.csv_file)))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
