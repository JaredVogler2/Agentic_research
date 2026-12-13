#!/usr/bin/env python3
"""Evidence-budgeted context experiments and Kiro configuration manifests.

This stdlib-only tool provides two forms of evidence:

1. A canonical manifest of the Kiro harness configuration that was evaluated.
2. A deterministic synthetic experiment comparing full disclosure, naive head
   truncation, and query-driven progressive disclosure.

The experiment measures characters disclosed by the simulated tool boundary.
It does not measure model tokens, Kiro credits, or coding-task quality.
"""

import argparse
import hashlib
import json
import os
import platform
import random
import re
import statistics
import sys
from pathlib import Path

SCHEMA_VERSION = 1
ENV_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
CONFIG_GLOBS = (
    ".kiro/agents/*.json",
    ".kiro/hooks/*.json",
    ".kiro/hooks/scripts/*.py",
    ".kiro/settings/*.json",
    ".kiro/skills/*/SKILL.md",
    ".kiro/steering/**/*.md",
    "proxy/kiro_mcp_proxy.py",
    "proxy/proxy.example.json",
)


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(value):
    return hashlib.sha256(value).hexdigest()


def sha256_value(value):
    return sha256_bytes(canonical_bytes(value))


def read_text(path):
    return Path(path).read_text(encoding="utf-8", errors="replace")


def load_json(path):
    return json.loads(read_text(path))


def role_for(path):
    value = path.as_posix()
    if "/agents/" in value:
        return "agent"
    if "/hooks/" in value:
        return "hook"
    if "/settings/" in value and ".example." in value:
        return "mcp-settings-example"
    if "/settings/" in value:
        return "mcp-settings"
    if "/skills/" in value:
        return "skill"
    if "/steering/" in value:
        return "steering"
    if value.endswith("proxy/kiro_mcp_proxy.py"):
        return "proxy-implementation"
    if value.endswith("proxy.example.json"):
        return "proxy-policy-example"
    return "configuration"


def environment_names(value):
    names = set()
    if isinstance(value, dict):
        for item in value.values():
            names.update(environment_names(item))
    elif isinstance(value, list):
        for item in value:
            names.update(environment_names(item))
    elif isinstance(value, str):
        names.update(ENV_REF.findall(value))
    return names


def add_finding(findings, level, code, message, paths=None):
    findings.append({
        "level": level,
        "code": code,
        "message": message,
        "paths": sorted(paths or []),
    })


def build_manifest(root):
    """Build a secret-free manifest and semantic consistency findings."""
    root = Path(root).resolve()
    files = []
    json_docs = {}
    env_names = set()

    selected = set()
    for pattern in CONFIG_GLOBS:
        selected.update(p for p in root.glob(pattern) if p.is_file())

    for path in sorted(selected):
        rel = path.relative_to(root).as_posix()
        data = path.read_bytes()
        files.append({
            "path": rel,
            "role": role_for(Path(rel)),
            "bytes": len(data),
            "sha256": sha256_bytes(data),
        })
        if path.suffix == ".json":
            try:
                doc = json.loads(data.decode("utf-8"))
                json_docs[rel] = doc
                env_names.update(environment_names(doc))
            except (UnicodeDecodeError, ValueError):
                json_docs[rel] = None

    findings = []
    invalid = sorted(path for path, doc in json_docs.items() if doc is None)
    for path in invalid:
        add_finding(findings, "error", "invalid-json", "Configuration file is not valid JSON.", [path])

    non_example_servers = set()
    example_servers = set()
    proxy_server_names = set()
    example_proxy_upstreams = set()
    enabled_servers = set()

    for path, doc in json_docs.items():
        if not isinstance(doc, dict):
            continue
        servers = doc.get("mcpServers")
        if isinstance(servers, dict):
            is_example = ".example." in path
            target = example_servers if is_example else non_example_servers
            target.update(servers)
            for name, cfg in servers.items():
                if is_example and ("proxy" in path or name == "bounded"):
                    proxy_server_names.add(name)
                if not is_example and isinstance(cfg, dict) and cfg.get("disabled") is False:
                    enabled_servers.add(name)
        upstreams = doc.get("upstreams")
        if isinstance(upstreams, dict):
            example_proxy_upstreams.update(upstreams)

    known_non_example_servers = non_example_servers
    agent_selectors = {}
    permission_prefixes = {}
    for path, doc in json_docs.items():
        if "/agents/" not in path or not isinstance(doc, dict):
            continue
        selectors = sorted({tool[1:] for tool in doc.get("tools", []) if isinstance(tool, str) and tool.startswith("@")})
        prefixes = set()
        rules = doc.get("permissions", {}).get("rules", []) if isinstance(doc.get("permissions"), dict) else []
        for rule in rules:
            if not isinstance(rule, dict) or rule.get("capability") != "mcp":
                continue
            for pattern in rule.get("match", []):
                if isinstance(pattern, str) and "/" in pattern:
                    prefixes.add(pattern.split("/", 1)[0])
        agent_selectors[path] = selectors
        permission_prefixes[path] = sorted(prefixes)
        for server in selectors:
            if server not in known_non_example_servers:
                add_finding(findings, "error", "unknown-agent-server", "Agent selects an MCP server absent from checked settings: %s" % server, [path])
        for server in prefixes:
            if server not in known_non_example_servers:
                add_finding(findings, "error", "unknown-permission-prefix", "Agent permission references an MCP server absent from checked settings: %s" % server, [path])

    # A protective hook may be installed before the optional example proxy.
    # This is a static declaration check, never evidence of enforcement.
    guard_script = ".kiro/hooks/scripts/sql_guard.py"
    has_proxy_guard = False
    hook_matchers = {}
    for path, doc in json_docs.items():
        if "/hooks/" not in path or not isinstance(doc, dict):
            continue
        matchers = []
        for hook in doc.get("hooks", []):
            matcher = hook.get("matcher") if isinstance(hook, dict) else None
            if isinstance(matcher, str):
                matchers.append(matcher)
                if matcher.startswith("@"):
                    server = matcher[1:].split("/", 1)[0]
                    protective = (
                        path == ".kiro/hooks/sql-write-guard.json" and doc.get("version") == "v1"
                        and matcher == "@bounded" and hook.get("enabled", True) is True
                        and hook.get("trigger") == "PreToolUse"
                        and hook.get("action") == {"type": "command", "command": "python3 " + guard_script}
                        and (root / guard_script).is_file()
                    )
                    has_proxy_guard |= protective
                    if protective and server in proxy_server_names and server not in known_non_example_servers:
                        add_finding(findings, "warning", "example-only-guard",
                                    "SQL guard targets the example-only bounded proxy. Confirm the deployed server name and hook.",
                                    [path])
                    elif server not in known_non_example_servers:
                        add_finding(findings, "error", "unknown-hook-server", "Hook matcher references an MCP server absent from checked settings: %s" % server, [path])
        hook_matchers[path] = sorted(matchers)

    sql_upstreams = sorted(example_proxy_upstreams & {"teradata", "sqlserver"})
    if sql_upstreams and "bounded" in (proxy_server_names | enabled_servers) and not has_proxy_guard:
        add_finding(
            findings,
            "warning",
            "proxied-sql-hook-gap",
            "The example proxy policy can expose SQL upstreams, but no enabled server-wide SQL guard was recognized for @bounded. Add it before enabling proxied SQL.",
            [".kiro/hooks/sql-write-guard.json", ".kiro/settings/mcp.proxy.example.json", "proxy/proxy.example.json"],
        )

    overlap = sorted(enabled_servers & example_proxy_upstreams)
    if overlap and "bounded" in enabled_servers:
        add_finding(
            findings,
            "warning",
            "duplicate-direct-and-proxy",
            "The same upstream is enabled directly and through bounded: %s" % ", ".join(overlap),
        )

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "kind": "kiro-repository-config-manifest",
        "scope": "repository files; example files are inventoried separately and runtime user configuration is not captured",
        "files": files,
        "inventory": {
            "non_example_server_declarations": sorted(non_example_servers),
            "example_server_declarations": sorted(example_servers),
            "proxy_server_names": sorted(proxy_server_names),
            "example_proxy_upstreams": sorted(example_proxy_upstreams),
            "enabled_servers": sorted(enabled_servers),
            "agent_selectors": agent_selectors,
            "permission_prefixes": permission_prefixes,
            "hook_matchers": hook_matchers,
            "environment_variable_names": sorted(env_names),
        },
        "findings": sorted(findings, key=lambda item: (item["level"], item["code"], item["message"])),
    }
    manifest["config_digest"] = sha256_value(manifest)
    return manifest


def random_token(rng, length):
    alphabet = "abcdefghijkmnopqrstuvwxyz23456789"
    return "".join(rng.choice(alphabet) for _ in range(length))


def make_fixture(seed, row_count):
    """Create a deterministic retrieval task with one required evidence row."""
    rng = random.Random(seed)
    component = "component-%02d" % (seed % 11)
    target_index = (seed * 37) % row_count
    rows = []
    for index in range(row_count):
        is_target = index == target_index
        row_component = component if is_target else "component-%02d" % rng.randrange(11)
        severity = "critical" if is_target else rng.choice(["low", "medium", "high"])
        record_id = "R%03d-%04d" % (seed, index)
        detail = (
            "Required evidence for %s at deterministic position %d." % (component, index)
            if is_target
            else "Distractor observation %s." % random_token(rng, 24)
        )
        rows.append({
            "record_id": record_id,
            "component": row_component,
            "severity": severity,
            "summary": "Synthetic %s finding for %s" % (severity, row_component),
            "detail": detail,
            "noise": random_token(rng, 240),
        })
    task = {"component": component, "severity": "critical"}
    target = rows[target_index]
    contract = {
        "required_record_id": target["record_id"],
        "required_detail_digest": sha256_bytes(target["detail"].encode("utf-8")),
    }
    return {"seed": seed, "task": task, "rows": rows, "contract": contract, "target_index": target_index}


def disclosed_chars(value):
    return len(canonical_bytes(value).decode("utf-8"))


def receipt_for(run_id, variant, sequence, event, level, arguments, result, response_chars_before_bound, returned_chars, previous_hash):
    body = {
        "schema_version": SCHEMA_VERSION,
        "run_id": run_id,
        "variant": variant,
        "sequence": sequence,
        "event": event,
        "disclosure_level": level,
        "arguments_digest": sha256_value(arguments),
        "result_digest": sha256_value(result),
        "response_chars_before_bound": response_chars_before_bound,
        "returned_chars": returned_chars,
        "previous_receipt_hash": previous_hash,
    }
    body["receipt_hash"] = sha256_value(body)
    return body


def verify_receipts(receipts):
    previous = "0" * 64
    expected_sequence = 1
    run_id = None
    variant = None
    for receipt in receipts:
        if receipt.get("sequence") != expected_sequence:
            return False, "expected sequence %d" % expected_sequence
        if receipt.get("previous_receipt_hash") != previous:
            return False, "previous hash mismatch at sequence %d" % expected_sequence
        if run_id is None:
            run_id, variant = receipt.get("run_id"), receipt.get("variant")
        if receipt.get("run_id") != run_id or receipt.get("variant") != variant:
            return False, "run or variant changed inside receipt chain"
        body = dict(receipt)
        actual = body.pop("receipt_hash", None)
        expected = sha256_value(body)
        if actual != expected:
            return False, "receipt hash mismatch at sequence %d" % expected_sequence
        previous = actual
        expected_sequence += 1
    return bool(receipts), "ok" if receipts else "empty receipt chain"


def has_required_evidence(disclosed_rows, contract):
    for row in disclosed_rows:
        if row.get("record_id") != contract["required_record_id"]:
            continue
        digest = sha256_bytes(row.get("detail", "").encode("utf-8"))
        return digest == contract["required_detail_digest"]
    return False


def run_policy(fixture, policy, head_rows):
    rows = fixture["rows"]
    task = fixture["task"]
    contract = fixture["contract"]
    run_id = "seed-%03d-%s" % (fixture["seed"], policy)
    receipts = []
    previous = "0" * 64
    disclosed = []
    returned_total = 0
    raw_total = 0

    def record(event, level, arguments, result, response_chars_before_bound=None):
        nonlocal previous, returned_total, raw_total
        returned = disclosed_chars(result)
        raw = returned if response_chars_before_bound is None else response_chars_before_bound
        receipt = receipt_for(run_id, policy, len(receipts) + 1, event, level, arguments, result, raw, returned, previous)
        receipts.append(receipt)
        previous = receipt["receipt_hash"]
        returned_total += returned
        raw_total += raw

    all_chars = disclosed_chars(rows)
    if policy == "full":
        disclosed = list(rows)
        record("list_records", "D5-full", {}, disclosed, all_chars)
    elif policy == "head":
        disclosed = list(rows[:head_rows])
        record("list_records", "D3-bounded", {"limit": head_rows}, disclosed, all_chars)
    elif policy == "progressive":
        schema = {
            "fields": ["record_id", "component", "severity", "summary", "detail"],
            "queryable": ["component", "severity"],
            "detail_lookup": "record_id",
        }
        record("describe_records", "D1-schema", {}, schema)
        candidates = [
            {"record_id": row["record_id"], "component": row["component"], "severity": row["severity"], "summary": row["summary"]}
            for row in rows
            if row["component"] == task["component"] and row["severity"] == task["severity"]
        ]
        record("query_record_index", "D2-candidates", task, candidates)
        candidate_ids = {row["record_id"] for row in candidates}
        disclosed = [row for row in rows if row["record_id"] in candidate_ids]
        record("get_records", "D4-targeted", {"record_ids": sorted(candidate_ids)}, disclosed)
    else:
        raise ValueError("unknown policy: %s" % policy)

    valid, validation = verify_receipts(receipts)
    return {
        "run_id": run_id,
        "seed": fixture["seed"],
        "variant": policy,
        "target_index": fixture["target_index"],
        "row_count": len(rows),
        "tool_calls": len(receipts),
        "response_chars_before_bound": raw_total,
        "returned_chars": returned_total,
        "evidence_sufficient": has_required_evidence(disclosed, contract),
        "receipt_chain_valid": valid,
        "receipt_validation": validation,
        "receipts": receipts,
    }


def median(values):
    return statistics.median(values) if values else None


def run_experiment(seed_count=32, row_count=200, head_rows=20):
    repository_root = Path(__file__).resolve().parent.parent
    config_digest = build_manifest(repository_root)["config_digest"]
    runs = []
    fixture_digests = []
    for seed in range(1, seed_count + 1):
        fixture = make_fixture(seed, row_count)
        fixture_digests.append(sha256_value(fixture))
        for policy in ("full", "head", "progressive"):
            runs.append(run_policy(fixture, policy, head_rows))

    full_by_seed = {run["seed"]: run["returned_chars"] for run in runs if run["variant"] == "full"}
    summaries = {}
    for policy in ("full", "head", "progressive"):
        selected = [run for run in runs if run["variant"] == policy]
        reductions = [1.0 - (run["returned_chars"] / full_by_seed[run["seed"]]) for run in selected]
        summaries[policy] = {
            "runs": len(selected),
            "evidence_sufficient_runs": sum(1 for run in selected if run["evidence_sufficient"]),
            "evidence_sufficiency_rate": sum(1 for run in selected if run["evidence_sufficient"]) / len(selected),
            "median_returned_chars": median([run["returned_chars"] for run in selected]),
            "median_reduction_vs_full": median(reductions),
            "median_tool_calls": median([run["tool_calls"] for run in selected]),
            "valid_receipt_chains": sum(1 for run in selected if run["receipt_chain_valid"]),
        }

    public_runs = [{k: v for k, v in run.items() if k != "receipts"} for run in runs]
    all_receipts = [receipt for run in runs for receipt in run["receipts"]]
    chains = {
        run["run_id"]: {
            "variant": run["variant"],
            "receipt_count": len(run["receipts"]),
            "terminal_hash": run["receipts"][-1]["receipt_hash"],
        }
        for run in runs
    }
    result = {
        "schema_version": SCHEMA_VERSION,
        "kind": "synthetic-evidence-budget-experiment",
        "parameters": {
            "seed_count": seed_count,
            "row_count": row_count,
            "head_rows": head_rows,
            "policies": ["full", "head", "progressive"],
        },
        "provenance": {
            "configuration_digest": config_digest,
            "fixture_suite_digest": sha256_value(fixture_digests),
            "receipt_stream_digest": sha256_value(all_receipts),
            "implementation_sha256": sha256_bytes(Path(__file__).read_bytes()),
            "python_version": platform.python_version(),
        },
        "receipt_evidence": {
            "total_receipts": len(all_receipts),
            "chains": chains,
        },
        "measurement_scope": {
            "measured": ["serialized characters disclosed", "response characters before bounding", "evidence sufficiency", "tool calls", "receipt-chain validity"],
            "not_measured": ["source characters scanned", "model tokens", "Kiro credits", "agent answer quality", "live Kiro behavior"],
        },
        "summary": summaries,
        "runs": public_runs,
    }
    result["experiment_digest"] = sha256_value(result)
    return result, all_receipts


def pct(value):
    return "%.1f%%" % (100.0 * value)


def render_findings(result):
    p = result["parameters"]
    s = result["summary"]
    lines = [
        "# Synthetic findings: evidence-budgeted disclosure",
        "",
        "## Scope",
        "",
        "This report was generated by `benchmark/evidence_budget.py` from %d deterministic synthetic fixtures with %d records each. It measures serialized characters crossing the simulated tool boundary, required-evidence preservation, tool calls, and receipt-chain validity. It does **not** measure model tokens, Kiro credits, live Kiro behavior, or coding-task quality." % (p["seed_count"], p["row_count"]),
        "",
        "## Results",
        "",
        "| Policy | Evidence preserved | Median disclosed characters | Median reduction vs full | Median calls | Valid receipt chains |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    labels = {"full": "Full disclosure", "head": "First-%d truncation" % p["head_rows"], "progressive": "Schema + filtered index + exact fetch"}
    for policy in ("full", "head", "progressive"):
        row = s[policy]
        lines.append(
            "| %s | %d/%d (%s) | %g | %s | %g | %d/%d |" % (
                labels[policy], row["evidence_sufficient_runs"], row["runs"], pct(row["evidence_sufficiency_rate"]),
                row["median_returned_chars"], pct(row["median_reduction_vs_full"]), row["median_tool_calls"],
                row["valid_receipt_chains"], row["runs"],
            )
        )
    lines += [
        "",
        "## Findings",
        "",
        "1. **A character cap is not an evidence guarantee.** First-%d truncation reduced disclosed characters but preserved the required late-position record in only %s of fixtures." % (p["head_rows"], pct(s["head"]["evidence_sufficiency_rate"])),
        "2. **Query-driven progressive disclosure preserved the synthetic evidence contract.** The progressive policy retained required evidence in %s of fixtures while reducing median disclosed characters by %s relative to full disclosure." % (pct(s["progressive"]["evidence_sufficiency_rate"]), pct(s["progressive"]["median_reduction_vs_full"])),
        "3. **Efficiency shifted from context volume to interactions.** Progressive disclosure used a median of %g calls rather than %g. A live study must test whether the added round trips cost more than the context reduction saves." % (s["progressive"]["median_tool_calls"], s["full"]["median_tool_calls"]),
        "4. **The generated receipt set was anchored and internally verifiable.** All %d progressive runs produced valid per-chain hashes, expected receipt counts, and terminal hashes bound into the experiment artifact. With that artifact held trusted, verification detects changed, missing, reordered, interleaved, or cross-run records." % s["progressive"]["runs"],
        "",
        "## Interpretation boundary",
        "",
        "The experiment establishes a mechanism on synthetic structured data: filtering by task predicates and fetching exact evidence can dominate both full transfer and positional truncation. It does not establish that Kiro will choose the correct query, that the same reduction occurs on source code, or that fewer characters reduce credits. Those are preregistered live-study questions in the accompanying paper.",
        "",
        "## Reproduce",
        "",
        "```bash",
        "python3 benchmark/evidence_budget.py manifest --path . \\",
        "  --output benchmark/artifacts/kiro-config-manifest.json",
        "python3 benchmark/evidence_budget.py experiment \\",
        "  --seeds %d --rows %d --head-rows %d \\" % (p["seed_count"], p["row_count"], p["head_rows"]),
        "  --output-json benchmark/artifacts/evidence-budget.synthetic.json \\",
        "  --output-receipts benchmark/artifacts/evidence-budget.receipts.jsonl \\",
        "  --output-markdown docs/research/evidence-budgeted-findings.md",
        "python3 benchmark/evidence_budget.py verify-receipts benchmark/artifacts/evidence-budget.receipts.jsonl \\",
        "  --experiment benchmark/artifacts/evidence-budget.synthetic.json \\",
        "  --findings docs/research/evidence-budgeted-findings.md \\",
        "  --manifest benchmark/artifacts/kiro-config-manifest.json",
        "```",
        "",
        "Experiment digest: `%s`" % result["experiment_digest"],
        "",
    ]
    return "\n".join(lines)


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_receipts(path, receipts):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for receipt in receipts:
            fh.write(json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n")


def load_receipt_groups(path):
    groups = {}
    ordered_receipts = []
    closed = set()
    current = None
    with Path(path).open(encoding="utf-8") as fh:
        for number, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                receipt = json.loads(line)
            except ValueError as exc:
                raise ValueError("invalid JSON on line %d: %s" % (number, exc))
            key = (receipt.get("run_id"), receipt.get("variant"))
            if not all(isinstance(value, str) and value for value in key):
                raise ValueError("missing run_id or variant on line %d" % number)
            if key != current:
                if current is not None:
                    closed.add(current)
                if key in closed:
                    raise ValueError("receipt chain %s/%s is interleaved" % key)
                current = key
            groups.setdefault(key, []).append(receipt)
            ordered_receipts.append(receipt)
    if not ordered_receipts:
        raise ValueError("receipt stream is empty")
    return groups, ordered_receipts


def command_manifest(args):
    manifest = build_manifest(args.path)
    write_json(args.output, manifest)
    errors = sum(1 for item in manifest["findings"] if item["level"] == "error")
    warnings = sum(1 for item in manifest["findings"] if item["level"] == "warning")
    print("Wrote %s" % args.output)
    print("Configuration digest: %s" % manifest["config_digest"])
    print("Findings: %d errors, %d warnings" % (errors, warnings))
    for item in manifest["findings"]:
        print("  %s %s: %s" % (item["level"].upper(), item["code"], item["message"]))
    return 1 if errors else 0


def command_experiment(args):
    result, receipts = run_experiment(args.seeds, args.rows, args.head_rows)
    write_json(args.output_json, result)
    write_receipts(args.output_receipts, receipts)
    markdown = render_findings(result)
    path = Path(args.output_markdown)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(markdown, encoding="utf-8")
    print("Wrote %s" % args.output_json)
    print("Wrote %s" % args.output_receipts)
    print("Wrote %s" % args.output_markdown)
    for policy, summary in result["summary"].items():
        print("%s: evidence=%s, median_chars=%g, reduction=%s" % (
            policy, pct(summary["evidence_sufficiency_rate"]), summary["median_returned_chars"], pct(summary["median_reduction_vs_full"])
        ))
    return 0


def command_verify(args):
    try:
        groups, ordered_receipts = load_receipt_groups(args.path)
        experiment = load_json(args.experiment)
        manifest_artifact = load_json(args.manifest)
        experiment_text = read_text(args.experiment)
        receipt_text = read_text(args.path)
        findings_text = read_text(args.findings)
        manifest_text = read_text(args.manifest)
    except (OSError, ValueError) as exc:
        print("Receipt verification failed: %s" % exc, file=sys.stderr)
        return 1

    failed = []
    artifact_body = dict(experiment)
    recorded_digest = artifact_body.pop("experiment_digest", None)
    if recorded_digest != sha256_value(artifact_body):
        failed.append(("experiment", "experiment digest mismatch"))

    expected_evidence = experiment.get("receipt_evidence", {})
    expected_chains = expected_evidence.get("chains", {})
    actual_ids = {key[0] for key in groups}
    expected_ids = set(expected_chains)
    if actual_ids != expected_ids:
        missing = sorted(expected_ids - actual_ids)
        extra = sorted(actual_ids - expected_ids)
        failed.append(("receipt-set", "missing=%s extra=%s" % (missing, extra)))

    if expected_evidence.get("total_receipts") != len(ordered_receipts):
        failed.append(("receipt-set", "expected %s receipts, found %d" % (expected_evidence.get("total_receipts"), len(ordered_receipts))))
    expected_stream_digest = experiment.get("provenance", {}).get("receipt_stream_digest")
    if expected_stream_digest != sha256_value(ordered_receipts):
        failed.append(("receipt-set", "receipt stream digest mismatch"))

    for key, receipts in sorted(groups.items()):
        valid, reason = verify_receipts(receipts)
        if not valid:
            failed.append(("%s/%s" % key, reason))
            continue
        expected = expected_chains.get(key[0])
        if not isinstance(expected, dict):
            continue
        if expected.get("variant") != key[1]:
            failed.append((key[0], "variant differs from experiment artifact"))
        if expected.get("receipt_count") != len(receipts):
            failed.append((key[0], "expected %s receipts, found %d" % (expected.get("receipt_count"), len(receipts))))
        if expected.get("terminal_hash") != receipts[-1].get("receipt_hash"):
            failed.append((key[0], "terminal hash differs from experiment artifact"))

    params = experiment.get("parameters", {})
    try:
        fixture_digests = [
            sha256_value(make_fixture(seed, int(params["row_count"])))
            for seed in range(1, int(params["seed_count"]) + 1)
        ]
        if experiment.get("provenance", {}).get("fixture_suite_digest") != sha256_value(fixture_digests):
            failed.append(("fixtures", "fixture suite digest mismatch"))
    except (KeyError, TypeError, ValueError) as exc:
        failed.append(("fixtures", "cannot reconstruct fixtures: %s" % exc))

    current_implementation = sha256_bytes(Path(__file__).read_bytes())
    if experiment.get("provenance", {}).get("implementation_sha256") != current_implementation:
        failed.append(("implementation", "script hash differs from experiment artifact"))

    repository_root = Path(__file__).resolve().parent.parent
    current_manifest = build_manifest(repository_root)
    current_config_digest = current_manifest["config_digest"]
    if experiment.get("provenance", {}).get("configuration_digest") != current_config_digest:
        failed.append(("configuration", "repository configuration digest differs from experiment artifact"))
    if manifest_artifact != current_manifest:
        failed.append(("manifest", "standalone configuration manifest does not match repository configuration"))
    expected_manifest_text = json.dumps(current_manifest, indent=2, sort_keys=True) + "\n"
    if manifest_text != expected_manifest_text:
        failed.append(("manifest", "standalone configuration manifest serialization differs"))

    try:
        regenerated_result, regenerated_receipts = run_experiment(
            int(params["seed_count"]), int(params["row_count"]), int(params["head_rows"])
        )
        if regenerated_result != experiment:
            failed.append(("regeneration", "regenerated experiment does not match artifact"))
        if regenerated_receipts != ordered_receipts:
            failed.append(("regeneration", "regenerated receipt stream does not match artifact"))
        expected_experiment_text = json.dumps(regenerated_result, indent=2, sort_keys=True) + "\n"
        if experiment_text != expected_experiment_text:
            failed.append(("regeneration", "experiment JSON serialization differs"))
        expected_receipt_text = "".join(
            json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n"
            for receipt in regenerated_receipts
        )
        if receipt_text != expected_receipt_text:
            failed.append(("regeneration", "receipt JSONL serialization differs"))
        expected_findings_text = render_findings(regenerated_result)
        if findings_text != expected_findings_text:
            failed.append(("regeneration", "generated findings Markdown differs"))
    except (KeyError, TypeError, ValueError) as exc:
        failed.append(("regeneration", "cannot regenerate experiment: %s" % exc))

    if failed:
        for subject, reason in failed:
            print("FAIL %s: %s" % (subject, reason), file=sys.stderr)
        return 1
    print("Verified configuration manifest, deterministic artifact regeneration, experiment digest, fixture suite, implementation, and %d receipt chains containing %d receipts." % (len(groups), len(ordered_receipts)))
    return 0


def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)

    manifest = sub.add_parser("manifest", help="write a canonical Kiro configuration manifest")
    manifest.add_argument("--path", default=".", help="repository root")
    manifest.add_argument("--output", default="benchmark/artifacts/kiro-config-manifest.json")
    manifest.set_defaults(func=command_manifest)

    experiment = sub.add_parser("experiment", help="run the deterministic disclosure experiment")
    experiment.add_argument("--seeds", type=int, default=32)
    experiment.add_argument("--rows", type=int, default=200)
    experiment.add_argument("--head-rows", type=int, default=20)
    experiment.add_argument("--output-json", default="benchmark/artifacts/evidence-budget.synthetic.json")
    experiment.add_argument("--output-receipts", default="benchmark/artifacts/evidence-budget.receipts.jsonl")
    experiment.add_argument("--output-markdown", default="docs/research/evidence-budgeted-findings.md")
    experiment.set_defaults(func=command_experiment)

    verify = sub.add_parser("verify-receipts", help="verify all generated artifacts and anchored receipt chains")
    verify.add_argument("path")
    verify.add_argument("--experiment", required=True, help="experiment JSON that anchors expected chains")
    verify.add_argument("--findings", required=True, help="generated findings Markdown")
    verify.add_argument("--manifest", required=True, help="generated repository configuration manifest")
    verify.set_defaults(func=command_verify)
    return ap


def main(argv=None):
    args = parser().parse_args(argv)
    if getattr(args, "seeds", 1) < 1 or getattr(args, "rows", 1) < 1 or getattr(args, "head_rows", 1) < 1:
        print("seeds, rows, and head-rows must be positive", file=sys.stderr)
        return 2
    if args.command == "experiment" and args.head_rows >= args.rows:
        print("head-rows must be smaller than rows", file=sys.stderr)
        return 2
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
