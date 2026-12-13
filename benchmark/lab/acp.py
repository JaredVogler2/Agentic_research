"""Stage 05: instrumented ACP v1 client, event reducer, verifier, catalog and gated live adapter.

The same AcpClient, reducer and verifier serve the scripted agent and the live
adapter. Execution is established only by a completed turn, an actual tool
result and exactly one matching fresh receipt in the demo server's private
trace. A title, a replayed event or final prose never establishes execution.
"""

import json
import math
import os
import re
import stat
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

from .acp_demo import answer as demo_answer, tool_definitions as demo_tools
from .canonical import EvidenceError, dumps, jsonl, loads, value_digest
from .mcp import Session as McpSession, initialize as mcp_initialize
from .stage import Outcome

PROTOCOL = 1
SERVER_ID = re.compile(r"[a-z][a-z0-9_-]{0,31}")
ENV_NAME = re.compile(r"[A-Z_][A-Z0-9_]*")
SECRET_NAME = re.compile(r"(?i)(token|secret|password|passwd|key|credential|auth)")
ONE_TIME = ("allow_once", "reject_once")
PROMPTS = {
    "list_aircraft": "Use the demo tool to list the demo aircraft.",
    "weekly_cc4": "Use the demo tool to summarize CC4 actual hours from 2026-12-01 to 2026-12-07 inclusive. "
                  "Return the receipt and source job IDs.",
    "discovery_link": "Use the demo tool to retrieve job J102-03 and explain its discovery link.",
    "reversed": "Use the demo tool to summarize CC4 actual hours from 2026-12-07 to 2026-12-01 inclusive.",
}


# ---------------------------------------------------------------- catalog

def validate_catalog(data):
    """Return ({id: stdio spec}, {id: unavailable reason}). Raise EvidenceError for unsafe entries."""
    if type(data) is not dict or data.get("schema_version") != 1 or type(data.get("servers")) is not dict:
        raise EvidenceError("catalog must have schema_version 1 and a servers object")
    servers, unavailable = {}, {}
    for ident, spec in data["servers"].items():
        if not SERVER_ID.fullmatch(ident) or type(spec) is not dict:
            raise EvidenceError("invalid server id")
        if spec.get("transport") != "stdio":
            unavailable[ident] = "transport %s or its authentication is unsupported here" % spec.get("transport")
            continue
        if set(spec) - {"transport", "command", "args", "env", "description"}:
            raise EvidenceError("unexpected fields for stdio server %s" % ident)
        command, args = spec.get("command"), spec.get("args", [])
        if type(command) is not str or not os.path.isabs(command):
            raise EvidenceError("server %s needs an absolute executable" % ident)
        try:
            info = os.stat(command)
        except OSError:
            raise EvidenceError("server %s executable is missing" % ident) from None
        if not stat.S_ISREG(info.st_mode) or not os.access(command, os.X_OK):
            raise EvidenceError("server %s executable is not a regular executable file" % ident)
        if type(args) is not list or any(type(a) is not str or "\x00" in a for a in args):
            raise EvidenceError("server %s arguments must be an array of strings" % ident)
        env = spec.get("env", {})
        if type(env) is not dict or any(not ENV_NAME.fullmatch(k) or type(v) is not str for k, v in env.items()):
            raise EvidenceError("server %s environment must map names to backend strings" % ident)
        servers[ident] = {"command": command, "args": list(args), "env": dict(env)}
    return servers, unavailable


def resolve_selection(catalog, request):
    """Browser requests carry server IDs only. Commands, URLs, headers and environment values are refused."""
    if type(request) is not dict or set(request) != {"servers"} or type(request["servers"]) is not list:
        raise EvidenceError("selection must contain server IDs only")
    resolved = []
    for ident in request["servers"]:
        if ident not in catalog:
            raise EvidenceError("server %s is not approved" % ident)
        spec = catalog[ident]
        resolved.append({"name": ident, "command": spec["command"], "args": spec["args"],
                         "env": [{"name": k, "value": v} for k, v in sorted(spec["env"].items())]})
    return resolved


def redact(value, secrets=(), paths=()):
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k == "env" and isinstance(v, list):
                out[k] = [{"name": e.get("name"), "value": "<redacted>"} for e in v]
            else:
                out[k] = redact(v, secrets, paths)
        return out
    if isinstance(value, list):
        return [redact(v, secrets, paths) for v in value]
    if isinstance(value, str):
        for secret in secrets:
            if secret:
                value = value.replace(secret, "<redacted>")
        for path, label in paths:
            value = value.replace(path, label)
        return value
    return value


# ---------------------------------------------------------------- client

class AcpClient:
    """ACP v1 client over newline-delimited JSON-RPC. The reader starts before any request."""

    def __init__(self, command, *, cwd, env, stderr_path, policy, max_line=1 << 20):
        if type(command) is not list or not command or any(type(c) is not str for c in command):
            raise EvidenceError("agent command must be an argument array")
        self._stderr = open(stderr_path, "ab")
        self.process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=self._stderr, shell=False)
        self.policy, self.max_line = policy, max_line
        self.lock = threading.Lock()
        self.pending, self.events, self.agent_requests, self.sent = {}, [], [], []
        self.next_id, self.phase, self.prompt_count, self.active = 0, "idle", 0, None
        self.prompt_request = None
        self.disconnected, self.errors, self.capabilities, self.auth_methods = False, [], {}, []
        self.policy_calls = 0
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _write(self, message):
        line = (json.dumps(message, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        with self.lock:
            self.sent.append(message)
            self.process.stdin.write(line)
            self.process.stdin.flush()

    def _read(self):
        while True:
            line = self.process.stdout.readline(self.max_line + 1)
            if not line:
                break
            if len(line) > self.max_line or not line.endswith(b"\n"):
                self.errors.append("oversized or unterminated line")
                break
            try:
                message = loads(line)
            except EvidenceError:
                self.errors.append("invalid JSON line")
                continue
            if type(message) is not dict:
                continue
            if "method" not in message and "id" in message:
                waiter = self.pending.get(message["id"])
                if message["id"] == self.prompt_request:
                    with self.lock:
                        self.phase = "idle"
                if waiter is not None:
                    waiter["response"] = message
                    waiter["event"].set()
            elif "method" in message and "id" in message:
                self._answer(message)
            elif "method" in message:
                with self.lock:
                    self.events.append({"seq": len(self.events), "method": message["method"],
                                        "params": message.get("params") or {}, "phase": self.phase,
                                        "late": self.phase == "idle" and self.active is not None})
        self.disconnected = True
        for waiter in list(self.pending.values()):
            if waiter["response"] is None:
                waiter["response"] = {"error": {"code": "disconnected"}}
                waiter["event"].set()

    def _answer(self, message):
        method, params = message["method"], message.get("params") or {}
        self.agent_requests.append({"method": method, "phase": self.phase})
        if method == "session/request_permission":
            options = {o.get("optionId"): o.get("kind") for o in params.get("options", [])}
            self.policy_calls += 1
            choice = self.policy(params) if self.policy else None
            if choice in options and options[choice] in ONE_TIME:
                result = {"outcome": {"outcome": "selected", "optionId": choice}}
            else:
                result = {"outcome": {"outcome": "cancelled"}}
                if choice == "cancel":
                    self.notify("session/cancel", {"sessionId": params.get("sessionId")})
            self._write({"jsonrpc": "2.0", "id": message["id"], "result": result})
        else:
            self._write({"jsonrpc": "2.0", "id": message["id"],
                         "error": {"code": -32601, "message": "client does not implement %s" % method}})

    def request(self, method, params, timeout=20.0):
        self.next_id += 1
        ident = self.next_id
        if method == "session/prompt":
            self.prompt_request = ident
        waiter = {"event": threading.Event(), "response": None}
        self.pending[ident] = waiter
        self._write({"jsonrpc": "2.0", "id": ident, "method": method, "params": params})
        if not waiter["event"].wait(timeout):
            raise TimeoutError("no response to %s" % method)
        del self.pending[ident]
        return waiter["response"]

    def notify(self, method, params):
        self._write({"jsonrpc": "2.0", "method": method, "params": params})

    def initialize(self):
        reply = self.request("initialize", {"protocolVersion": PROTOCOL, "clientInfo": {"name": "benchmark-lab",
                                                                                        "version": "1"},
                                            "clientCapabilities": {"fs": {"readTextFile": False,
                                                                          "writeTextFile": False}, "terminal": False}})
        result = reply.get("result") or {}
        if result.get("protocolVersion") != PROTOCOL:
            raise EvidenceError("agent did not negotiate ACP v1")
        self.capabilities, self.auth_methods = result.get("agentCapabilities") or {}, result.get("authMethods") or []
        return result

    def extension_methods(self):
        return ((self.capabilities.get("_meta") or {}).get("kiro") or {}).get("extensionMethods") or []

    def new_session(self, cwd, servers):
        if not os.path.isabs(cwd):
            raise EvidenceError("session cwd must be absolute")
        reply = self.request("session/new", {"cwd": cwd, "mcpServers": servers})
        if "result" not in reply:
            raise EvidenceError("session/new failed")
        return reply["result"]

    def load_session(self, session, cwd, servers):
        if not self.capabilities.get("loadSession"):
            raise EvidenceError("agent does not advertise session/load")
        self.phase = "load"
        try:
            return self.request("session/load", {"sessionId": session, "cwd": cwd, "mcpServers": servers})
        finally:
            self.phase = "idle"

    def set_option(self, session, advertised, config_id, value):
        option = next((o for o in advertised if o.get("id") == config_id), None)
        if option is None or value not in option.get("options", []):
            raise EvidenceError("option %s=%s was not advertised" % (config_id, value))
        return self.request("session/set_config_option", {"sessionId": session, "configId": config_id, "value": value})

    def usage(self):
        if "_kiro/account/getUsage" not in self.extension_methods():
            return None
        reply = self.request("_kiro/account/getUsage", {})
        return reply.get("result")

    def prompt(self, session, text, timeout):
        if self.active is not None and self.phase == "prompt":
            raise EvidenceError("one active prompt per session")
        start = len(self.events)
        self.prompt_count += 1
        self.active, self.phase = session, "prompt"
        try:
            reply = self.request("session/prompt", {"sessionId": session, "prompt": [{"type": "text", "text": text}]},
                                 timeout)
        except TimeoutError:
            reply = {"error": {"code": "timeout"}}
        self.phase = "idle"
        return reply, start

    def turn_events(self, start, settle=0.3):
        time.sleep(settle)
        with self.lock:
            return list(self.events[start:])

    def close(self, timeout=5.0):
        begin = time.monotonic()
        try:
            if self.process.stdin:
                self.process.stdin.close()
            self.process.wait(timeout=timeout)
        except (subprocess.TimeoutExpired, OSError):
            self.process.kill()
            self.process.wait(timeout=timeout)
        finally:
            self._stderr.close()
        elapsed = time.monotonic() - begin
        return {"exit": self.process.returncode, "bounded": elapsed <= 2 * timeout}


# ---------------------------------------------------------------- reducer and verifier

def reduce(events, session):
    turn = {"calls": {}, "text": "", "duplicates": 0, "late": 0, "replay": 0, "info": [], "conflicts": []}
    seen = set()
    for event in events:
        params = event["params"]
        if event["method"] == "_kiro.dev/metadata":
            turn["info"].append({"v2_metadata": params.get("contextUsagePercentage")})
            continue
        if event["method"] != "session/update" or params.get("sessionId") != session:
            continue
        update = params.get("update") or {}
        if event["phase"] == "load" or (params.get("_meta") or {}).get("replay"):
            turn["replay"] += 1
            turn.setdefault("replayed_calls", set()).add(update.get("toolCallId"))
            continue
        if event["late"]:
            turn["late"] += 1
            continue
        fingerprint = value_digest(update)
        if fingerprint in seen:
            turn["duplicates"] += 1
            continue
        seen.add(fingerprint)
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk":
            turn["text"] += (update.get("content") or {}).get("text", "")
        elif kind == "session_info_update":
            turn["info"].append(((update.get("_meta") or {}).get("kiro") or {}))
        elif kind in ("tool_call", "tool_call_update"):
            call = turn["calls"].setdefault(update.get("toolCallId"), {"input": None, "terminal": []})
            if "rawInput" in update:
                call["input"] = update["rawInput"]
            if update.get("status") in ("completed", "failed"):
                call["terminal"].append(update)
    for ident, call in turn["calls"].items():
        if len({value_digest(u) for u in call["terminal"]}) > 1:
            turn["conflicts"].append(ident)
    return turn


def _consistent(raw):
    if type(raw) is not dict or "rpcError" in raw:
        return None, "rpc_failure"
    structured, content = raw.get("structuredContent"), raw.get("content")
    if type(structured) is not dict or type(content) is not list or len(content) != 1:
        return None, "malformed"
    try:
        text = loads(content[0].get("text", ""))
    except EvidenceError:
        return None, "text_conflict"
    if value_digest(text) != value_digest(structured):
        return None, "text_conflict"
    if raw.get("isError", False) is not False:
        return structured, "tool_error"
    return structured, None


def oracle_expect(fixture, expectations, tool, arguments):
    """Independent expectations: ACP_test's published cases first, then a direct recomputation."""
    if tool == "get_demo_rework_summary":
        for case in expectations["summaryCases"]:
            if case["arguments"] == arguments:
                return {"status": "ok", "result": case["expected"]}
        if arguments.get("start_date", "") > arguments.get("end_date", "~"):
            return {"status": "error", "code": "invalid-range"}
    if tool == "get_demo_job" and arguments == {"job_id": expectations["jobCase"]["job_id"]}:
        return {"status": "ok", "job": expectations["jobCase"]}
    if tool == "list_demo_aircraft" and not arguments:
        return {"status": "ok", "result": {"aircraft": [{"aircraft_id": a["aircraft_id"], "label": a["label"]}
                                                        for a in fixture["aircraft"]]}}
    try:
        return {"status": "ok", "result": demo_answer(fixture, tool, arguments)}
    except ValueError as exc:
        return {"status": "error", "code": str(exc).split(":", 1)[0]}


def _oracle_ok(expected, envelope):
    if expected["status"] == "error":
        return envelope.get("status") == "error" and envelope["error"]["code"] == expected["code"]
    if envelope.get("status") != "ok":
        return False
    if "job" in expected:
        job, want = envelope["result"]["job"], expected["job"]
        return (job["actual_hours"], job["charge_code"], job["discovery_job_id"]) == (
            want["expected_actual_hours"], want["expected_charge_code"], want["expected_discovery_job_id"])
    return value_digest(envelope["result"]) == value_digest(expected["result"])


def _final_ok(expected, text):
    if expected["status"] == "error":
        return expected["code"] in text
    if "job" in expected:
        return expected["job"]["expected_discovery_job_id"] in text
    result = expected["result"]
    if "aircraft" in result:
        return all(a["aircraft_id"] in text for a in result["aircraft"])
    return str(result["total_actual_hours"]) in text and all(i in text for i in result["source_job_ids"])


def verify(reply, turn, trace, used, fixture, expectations, runs):
    """Score invocation, oracle result and final answer separately. Returns a disposition record."""
    out = {"invocation": False, "oracle": False, "final": False}
    error = reply.get("error")
    stop = (reply.get("result") or {}).get("stopReason")
    if error:
        return dict(out, disposition="uncertain" if error.get("code") in ("disconnected", "timeout") else "rejected",
                    reason="prompt %s" % error.get("code"))
    if stop == "refusal":
        return dict(out, disposition="refused", reason="agent refused without a tool result")
    if stop == "cancelled":
        return dict(out, disposition="cancelled", reason="turn cancelled")
    if stop != "end_turn":
        return dict(out, disposition="uncertain", reason="stop reason %s" % stop)
    if turn["conflicts"]:
        return dict(out, disposition="rejected", reason="conflicting terminal tool events")
    completed = [(i, c) for i, c in turn["calls"].items() if any(u["status"] == "completed" for u in c["terminal"])]
    failed = [(i, c) for i, c in turn["calls"].items() if c["terminal"] and not completed]
    if not completed:
        if failed and any(_consistent(u.get("rawOutput"))[1] == "tool_error" for _, c in failed for u in c["terminal"]
                          if u.get("rawOutput")):
            return dict(out, disposition="tool_error", reason="tool reported isError, distinct from RPC failure")
        if failed and any(u.get("rawOutput", {}).get("rpcError") for _, c in failed for u in c["terminal"]):
            return dict(out, disposition="rpc_failure", reason="MCP RPC failure")
        if failed:
            return dict(out, disposition="denied", reason="tool call ended without execution")
        if turn["replay"]:
            return dict(out, disposition="rejected", reason="replayed events cannot establish execution")
        return dict(out, disposition="rejected", reason="no tool result; prose cannot establish execution")
    if len(completed) != 1:
        return dict(out, disposition="rejected", reason="more than one completed tool call")
    ident, call = completed[0]
    update = next(u for u in call["terminal"] if u["status"] == "completed")
    envelope, problem = _consistent(update.get("rawOutput"))
    if problem:
        return dict(out, disposition="rejected" if problem != "tool_error" else "tool_error", reason=problem)
    receipt = envelope.get("receipt")
    arguments = call["input"] or {}
    if type(receipt) is not dict or not receipt.get("receiptId"):
        unclaimed = [r for r in trace if r.get("event") == "call" and r["arguments"] == dict(sorted(arguments.items()))
                     and r["receiptId"] not in used]
        return dict(out, disposition="partial", reason="tool result lacks receipt identifiers",
                    partial_trace_candidates=len(unclaimed))
    matches = [r for r in trace if r.get("event") == "call" and r.get("receiptId") == receipt["receiptId"]]
    body = {k: v for k, v in envelope.items() if k != "receipt"}
    if len(matches) != 1:
        return dict(out, disposition="rejected", reason="receipt not found exactly once in the fresh server trace")
    record = matches[0]
    checks = {"processRunId": record["processRunId"] == receipt.get("processRunId") and record["processRunId"] in runs,
              "tool": record["tool"] == receipt.get("tool"),
              "arguments": record["arguments"] == dict(sorted(arguments.items())) == receipt.get("arguments"),
              "snapshot": record["snapshot"] == receipt.get("snapshot"),
              "result": record["result_sha256"] == value_digest(body)}
    if not all(checks.values()) or receipt["receiptId"] in used:
        failed_checks = [k for k, v in checks.items() if not v] or ["already claimed"]
        return dict(out, disposition="rejected", reason="receipt mismatch: %s" % ", ".join(failed_checks))
    used.add(receipt["receiptId"])
    expected = oracle_expect(fixture, expectations, record["tool"], arguments)
    out.update(invocation=True, oracle=_oracle_ok(expected, envelope), final=_final_ok(expected, turn["text"]))
    if envelope.get("status") == "error":
        return dict(out, disposition="server_validation" if out["oracle"] else "oracle_disagreement",
                    reason="server validation %s observed" % envelope["error"]["code"])
    return dict(out, disposition="verified" if out["oracle"] else "oracle_disagreement",
                reason="receipt, process run, tool, arguments, snapshot and result digest matched")


def canary_baseline(turn_events, session, fixture, expectations, tool, arguments):
    """The earlier rule: a completed tool card plus prose with the expected values, ignoring receipts."""
    cards = [e for e in turn_events if e["method"] == "session/update"
             and (e["params"].get("update") or {}).get("status") == "completed"]
    text = "".join((e["params"].get("update") or {}).get("content", {}).get("text", "") for e in turn_events
                   if e["method"] == "session/update"
                   and (e["params"].get("update") or {}).get("sessionUpdate") == "agent_message_chunk")
    return bool(cards) and _final_ok(oracle_expect(fixture, expectations, tool, arguments), text)


# ---------------------------------------------------------------- live adapter

def live_prerequisites(options, environ, selection, approvals):
    """Return the missing prerequisites. An empty list allows a launch by argument array."""
    missing = []
    if not options.get("live"):
        missing.append("explicit --live switch")
    try:
        budget = float(environ.get("LIVE_BUDGET_CREDITS", "0"))
    except ValueError:
        budget = 0.0
    if not (math.isfinite(budget) and budget > 0):
        missing.append("positive finite LIVE_BUDGET_CREDITS")
    binary = environ.get("KIRO_BIN", "")
    if not binary:
        missing.append("approved KIRO_BIN")
    elif not os.path.isabs(binary) or not os.access(binary, os.X_OK):
        missing.append("absolute executable KIRO_BIN")
    elif binary not in approvals.get("binaries", []):
        missing.append("KIRO_BIN listed in the operator approval record")
    if not approvals.get("organization_sign_in_confirmed"):
        missing.append("operator confirmation of existing organization sign-in")
    if not approvals.get("pilot_plan_sha256"):
        missing.append("frozen Stage 13 pilot plan approval")
    if selection != ["demo"]:
        missing.append("safe synthetic inventory (demo server only)")
    return missing


class LiveAdapter:
    """Same client, reducer and verifier as the scripted path. Records each attempt before dispatch."""

    def __init__(self, options, environ, approvals, ledger):
        self.options, self.environ, self.approvals, self.ledger = options, environ, approvals, ledger

    def start(self, selection, cwd, stderr_path, policy):
        missing = live_prerequisites(self.options, self.environ, selection, self.approvals)
        self.ledger.append({"event": "live_attempt", "missing": missing, "dispatched": not missing})
        if missing:
            return None, missing
        command = [self.environ["KIRO_BIN"], *self.approvals.get("args", ["acp"])]
        env = {"PATH": self.environ.get("PATH", os.defpath), "HOME": self.environ.get("HOME", "")}
        return AcpClient(command, cwd=cwd, env=env, stderr_path=stderr_path, policy=policy), []


# ---------------------------------------------------------------- scenario runner

SCENARIOS = {
    # name: (engine, behavior, turns, policy, server fault)
    "three_turn_v3": ("v3", "normal", ("list_aircraft", "weekly_cc4", "discovery_link"), None, None),
    "three_turn_v2": ("v2", "normal", ("list_aircraft", "weekly_cc4", "discovery_link"), None, None),
    "absent_extensions": ("v3", "absent_extensions", ("weekly_cc4",), None, None),
    "reversed_dates": ("v3", "normal", ("reversed",), None, None),
    "agent_refusal": ("v3", "refusal", ("weekly_cc4",), None, None),
    "wrong_receipt": ("v3", "wrong_receipt", ("weekly_cc4",), None, None),
    "expired_receipt": ("v3", "expired_receipt", ("weekly_cc4",), None, None),
    "forged_prose": ("v3", "forged_prose", ("weekly_cc4",), None, None),
    "duplicate_events": ("v3", "duplicate_events", ("weekly_cc4",), None, None),
    "late_events": ("v3", "late_events", ("weekly_cc4",), None, None),
    "conflicting_events": ("v3", "conflicting_events", ("weekly_cc4",), None, None),
    "permission_allowed": ("v3", "permission", ("weekly_cc4",), "allow-once", None),
    "automatic_policy": ("v3", "normal", ("weekly_cc4",), "fail-if-called", None),
    "denial": ("v3", "denial", ("weekly_cc4",), "reject-once", None),
    "process_death": ("v3", "process_death", ("weekly_cc4",), None, None),
    "unsupported_callback": ("v3", "unsupported_callback", ("weekly_cc4",), None, None),
    "oracle_disagreement": ("v3", "normal", ("weekly_cc4",), None, "wrong_hours"),
    "budget_exhaustion": ("v3", "budget", ("list_aircraft", "weekly_cc4", "discovery_link"), None, None),
    "cancellation": ("v3", "cancellation", ("weekly_cc4",), "cancel", None),
    "mcp_tool_error": ("v3", "normal", ("weekly_cc4",), None, "tool_error"),
    "missing_identifiers": ("v3", "missing_identifiers", ("weekly_cc4",), None, None),
}


class Harness:
    def __init__(self, private, repo_root, fixture_path, expectations_path, timeout, secret="lab-demo-secret-0001"):
        self.private, self.repo_root, self.timeout, self.secret = Path(private), Path(repo_root), timeout, secret
        self.fixture_path = fixture_path
        self.fixture = loads(Path(fixture_path).read_bytes())
        self.expectations = loads(Path(expectations_path).read_bytes())
        for name in ("server", "workspace", "state", "logs"):
            (self.private / name).mkdir(mode=0o700, parents=True, exist_ok=True)
        self.env = {"PATH": os.environ.get("PATH", os.defpath), "PYTHONPATH": str(self.repo_root), "LANG": "C.UTF-8"}

    def catalog(self, name, fault=None, extra=None):
        config = self.private / "server" / ("%s.json" % name)
        trace = self.private / "server" / ("%s.trace.jsonl" % name)
        config.write_bytes(dumps({"server": {"name": "acp-demo", "version": "1"}, "handler": "acpdemo",
                                  "tools": demo_tools(),
                                  "data": {"fixture": str(self.fixture_path), "trace": str(trace), "fault": fault}}))
        servers = {"demo": {"transport": "stdio", "command": sys.executable,
                            "args": ["-m", "benchmark.lab.mcp", str(config)],
                            "env": {"PYTHONPATH": str(self.repo_root), "DEMO_TOKEN": self.secret}}}
        servers.update(extra or {})
        return {"schema_version": 1, "servers": servers}, trace

    def _trace(self, path):
        if not path.exists():
            return [], set()
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        return rows, {r["processRunId"] for r in rows if r.get("event") == "started"}

    def direct_control(self):
        catalog, trace = self.catalog("direct")
        servers, _ = validate_catalog(catalog)
        spec = servers["demo"]
        session = McpSession([spec["command"], *spec["args"]], cwd=str(self.private / "workspace"),
                             env={**self.env, **spec["env"]}, stderr_path=self.private / "logs" / "direct.stderr")
        results = []
        try:
            mcp_initialize(session)
            for tool, arguments in (("list_demo_aircraft", {}),
                                    ("get_demo_rework_summary", {"start_date": "2026-12-01", "end_date": "2026-12-07"}),
                                    ("get_demo_job", {"job_id": "J102-03"})):
                reply = session.request("tools/call", {"name": tool, "arguments": arguments})
                results.append((tool, arguments, reply.result))
        finally:
            session.close()
        rows, runs = self._trace(trace)
        used, dispositions = set(), []
        for tool, arguments, result in results:
            update = {"status": "completed", "rawOutput": result}
            turn = {"calls": {"c": {"input": arguments, "terminal": [update]}}, "text": "", "conflicts": [],
                    "replay": 0}
            turn["text"] = json.dumps(result["structuredContent"])
            dispositions.append(verify({"result": {"stopReason": "end_turn"}}, turn, rows, used, self.fixture,
                                       self.expectations, runs))
        stale = results[1][2]["structuredContent"]["receipt"]
        (self.private / "state" / "stale-receipt.json").write_text(json.dumps(stale), encoding="utf-8")
        return {"disposition": "verified" if all(d["disposition"] == "verified" for d in dispositions) else "rejected",
                "turns": dispositions, "process_runs": len(runs), "prompts": 0}

    def scenario(self, name):
        engine, behavior, turns, policy_name, fault = SCENARIOS[name]
        catalog, trace = self.catalog(name, fault)
        servers, _ = validate_catalog(catalog)
        selection = resolve_selection(servers, {"servers": ["demo"]})
        calls = Counter()

        def policy(params):
            calls[policy_name] += 1
            if policy_name == "fail-if-called":
                return None
            return policy_name

        state = self.private / "state" / name
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        if behavior == "expired_receipt":
            (state / "stale-receipt.json").write_bytes((self.private / "state" / "stale-receipt.json").read_bytes())
        command = [sys.executable, "-m", "benchmark.lab.scripted_agent", "--engine", engine, "--behavior", behavior,
                   "--state", str(state)]
        client = AcpClient(command, cwd=str(self.private / "workspace"), env=self.env,
                           stderr_path=self.private / "logs" / ("%s.stderr" % name), policy=policy)
        record = {"scenario": name, "engine": engine, "turns": [], "usage": [], "info": []}
        used = set()
        try:
            client.initialize()
            created = client.new_session(str(self.private / "workspace"), selection)
            session = created["sessionId"]
            record["info"].extend(reduce(client.turn_events(0, settle=0.1), session)["info"])
            if created.get("configOptions"):
                client.set_option(session, created["configOptions"], "effort", "high")
            for turn_name in turns:
                before = client.usage()
                if before is not None and before.get("credits", {}).get("remaining", 1) <= 0:
                    record["turns"].append({"disposition": "budget_stop", "reason": "allowance exhausted before turn"})
                    break
                reply, start = client.prompt(session, PROMPTS[turn_name], self.timeout)
                events = client.turn_events(start)
                turn = reduce(events, session)
                rows, runs = self._trace(trace)
                result = verify(reply, turn, rows, used, self.fixture, self.expectations, runs)
                tool, arguments = _intent(turn_name)
                result["baseline_accepts"] = canary_baseline(events, session, self.fixture, self.expectations, tool,
                                                             arguments)
                result.update(duplicates=turn["duplicates"], late=turn["late"], replay=turn["replay"])
                record["info"].extend(turn["info"])
                record["turns"].append(result)
                after = None if client.disconnected else client.usage()
                record["usage"].append({"before": before, "after": after})
                if client.disconnected:
                    break
                if after is not None and after.get("credits", {}).get("remaining", 1) <= 0 and turn_name != turns[-1]:
                    record["turns"].append({"disposition": "budget_stop", "reason": "allowance exhausted after turn",
                                            "baseline_accepts": False})
                    break
        finally:
            record["shutdown"] = client.close()
            record["prompts"] = client.prompt_count
            record["policy_calls"] = client.policy_calls
            record["agent_requests"] = client.agent_requests
            record["sent"] = redact(client.sent, (self.secret,), ((str(self.private), "$PRIVATE"),
                                                                    (str(self.repo_root), "$REPO")))
        dispositions = [t["disposition"] for t in record["turns"]]
        record["disposition"] = next((d for d in dispositions if d != "verified"), "verified")
        if name == "automatic_policy" and client.policy_calls:
            record["disposition"] = "rejected"
        return record

    def session_load_replay(self):
        catalog, trace = self.catalog("session_load")
        servers, _ = validate_catalog(catalog)
        selection = resolve_selection(servers, {"servers": ["demo"]})
        state = self.private / "state" / "session_load"
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        command = [sys.executable, "-m", "benchmark.lab.scripted_agent", "--engine", "v3", "--behavior",
                   "session_load", "--state", str(state)]
        first = AcpClient(command, cwd=str(self.private / "workspace"), env=self.env,
                          stderr_path=self.private / "logs" / "load-1.stderr", policy=None)
        first.initialize()
        session = first.new_session(str(self.private / "workspace"), selection)["sessionId"]
        reply, start = first.prompt(session, PROMPTS["weekly_cc4"], self.timeout)
        rows, runs = self._trace(trace)
        original = verify(reply, reduce(first.turn_events(start), session), rows, set(), self.fixture,
                          self.expectations, runs)
        shutdown = [first.close()]
        second = AcpClient(command, cwd=str(self.private / "workspace"), env=self.env,
                           stderr_path=self.private / "logs" / "load-2.stderr", policy=None)
        second.initialize()
        loaded = second.load_session(session, str(self.private / "workspace"), selection)
        events = second.turn_events(0)
        rows, runs = self._trace(trace)
        replayed = verify({"result": {"stopReason": "end_turn"}}, reduce(events, session), rows, set(), self.fixture,
                          self.expectations, runs)
        replayed["baseline_accepts"] = canary_baseline([dict(e, late=False) for e in events], session, self.fixture,
                                                       self.expectations, "get_demo_rework_summary",
                                                       {"start_date": "2026-12-01", "end_date": "2026-12-07"})
        shutdown.append(second.close())
        return {"scenario": "session_load_replay", "turns": [original, replayed], "disposition": replayed["disposition"],
                "prompts": first.prompt_count + second.prompt_count, "load_ok": "result" in loaded,
                "shutdown": {"exit": shutdown[-1]["exit"], "bounded": all(s["bounded"] for s in shutdown)}}

    def selection_change(self):
        catalog, trace = self.catalog("selection", extra={"demo_alt": {
            "transport": "stdio", "command": sys.executable, "args": ["-m", "benchmark.lab.mcp",
                                                                       str(self.private / "server" / "selection.json")],
            "env": {"PYTHONPATH": str(self.repo_root)}}})
        servers, _ = validate_catalog(catalog)
        calls = []
        (self.private / "state" / "selection").mkdir(mode=0o700, parents=True, exist_ok=True)
        command = [sys.executable, "-m", "benchmark.lab.scripted_agent", "--engine", "v3", "--behavior", "permission",
                   "--state", str(self.private / "state" / "selection")]
        sessions, turns, prompts, shutdown = [], [], 0, []
        for selection in (["demo"], ["demo", "demo_alt"]):
            client = AcpClient(command, cwd=str(self.private / "workspace"), env=self.env,
                               stderr_path=self.private / "logs" / "selection.stderr",
                               policy=lambda params: calls.append(params.get("sessionId")) or "allow-once")
            client.initialize()
            session = client.new_session(str(self.private / "workspace"),
                                         resolve_selection(servers, {"servers": selection}))["sessionId"]
            reply, start = client.prompt(session, PROMPTS["weekly_cc4"], self.timeout)
            rows, runs = self._trace(trace)
            turns.append(verify(reply, reduce(client.turn_events(start), session), rows, set(),
                                self.fixture, self.expectations, runs))
            sessions.append(session)
            prompts += client.prompt_count
            shutdown.append(client.close())
        fresh = len(calls) == 2 and all(t["disposition"] == "verified" for t in turns)
        return {"scenario": "selection_change", "turns": turns, "prompts": prompts, "policy_calls": len(calls),
                "disposition": "verified" if fresh else "rejected",
                "shutdown": {"exit": shutdown[-1]["exit"], "bounded": all(s["bounded"] for s in shutdown)}}

    def catalog_controls(self):
        out = {}
        missing, _ = self.catalog("missing")
        missing["servers"]["demo"]["command"] = str(self.private / "server" / "no-such-binary")
        bad = [{"schema_version": 1, "servers": {"demo": {"transport": "stdio", "command": sys.executable,
                                                          "args": ["-c", "x"], "url": "https://example.invalid"}}},
               {"schema_version": 1, "servers": {"demo": {"transport": "stdio", "command": "python3 -m server"}}},
               {"schema_version": 1, "servers": {"Bad ID": {"transport": "stdio", "command": sys.executable}}}]
        for label, data in [("missing_executable", missing)] + [("invalid_catalog_%d" % i, d) for i, d in enumerate(bad)]:
            try:
                validate_catalog(data)
                out[label] = "accepted"
            except EvidenceError:
                out[label] = "invalid_catalog"
        good, _ = self.catalog("browser")
        servers, unavailable = validate_catalog(dict(good, servers=dict(good["servers"], remote={
            "transport": "http", "url": "https://example.invalid/mcp"})))
        for label, request in (("browser_command", {"servers": ["demo"], "command": "/bin/sh"}),
                               ("browser_unknown", {"servers": ["evil"]}),
                               ("browser_env", {"servers": ["demo"], "env": {"X": "1"}})):
            try:
                resolve_selection(servers, request)
                out[label] = "accepted"
            except EvidenceError:
                out[label] = "invalid_catalog"
        out["remote_unavailable"] = "unavailable" if "remote" in unavailable else "accepted"
        return out


def _intent(turn_name):
    return {"list_aircraft": ("list_demo_aircraft", {}),
            "weekly_cc4": ("get_demo_rework_summary", {"start_date": "2026-12-01", "end_date": "2026-12-07"}),
            "discovery_link": ("get_demo_job", {"job_id": "J102-03"}),
            "reversed": ("get_demo_rework_summary", {"start_date": "2026-12-07", "end_date": "2026-12-01"})}[turn_name]


def live_controls(private, environ):
    """Every default or invalid live invocation must refuse before any process starts."""
    sentinel = Path(private) / "kiro-launched"
    fake = Path(private) / "fake-kiro"
    fake.write_text("#!/bin/sh\ntouch '%s'\n" % sentinel, encoding="utf-8")
    fake.chmod(0o700)
    approvals = {"binaries": [str(fake)], "organization_sign_in_confirmed": True, "pilot_plan_sha256": "0" * 64}
    cases = {
        "default_invocation": ({}, {"KIRO_BIN": str(fake), "LIVE_BUDGET_CREDITS": "5"}, ["demo"], approvals),
        "budget_zero": ({"live": True}, {"KIRO_BIN": str(fake), "LIVE_BUDGET_CREDITS": "0"}, ["demo"], approvals),
        "missing_kiro_bin": ({"live": True}, {"KIRO_BIN": "", "LIVE_BUDGET_CREDITS": "5"}, ["demo"], approvals),
        "relative_kiro_bin": ({"live": True}, {"KIRO_BIN": "kiro-cli", "LIVE_BUDGET_CREDITS": "5"}, ["demo"], approvals),
        "unapproved_inventory": ({"live": True}, {"KIRO_BIN": str(fake), "LIVE_BUDGET_CREDITS": "5"},
                                 ["demo", "other"], approvals),
    }
    out, ledger = {}, []
    for name, (options, env, selection, record) in cases.items():
        adapter = LiveAdapter(options, {"PATH": environ.get("PATH", os.defpath), **env}, record, ledger)
        client, missing = adapter.start(selection, str(private), Path(private) / "live.stderr", None)
        if client is not None:
            client.close()
        out[name] = {"refused": client is None, "missing": missing}
    actual = live_prerequisites({"live": False}, environ, ["demo"], {})
    return out, sentinel.exists(), actual


def execute(ctx):
    plan = ctx.plan_parameters()
    boot = ctx.upstream["00-bootstrap"]
    reference = ctx.run_root / "00-bootstrap" / "private" / "sources" / "ACP_test" / "reference"
    for name in ("demo_jobs.json", "expected_results.json"):
        ctx.upstream_file("00-bootstrap", "private/sources/ACP_test/reference/%s" % name)
    harness = Harness(ctx.private_dir, ctx.repo_root, reference / "demo_jobs.json", reference / "expected_results.json",
                      plan["turn_timeout_seconds"])
    results = {"direct_mcp_control": harness.direct_control()}
    for name in SCENARIOS:
        results[name] = harness.scenario(name)
    results["session_load_replay"] = harness.session_load_replay()
    results["selection_change"] = harness.selection_change()
    catalog = harness.catalog_controls()
    results["missing_executable"] = {"disposition": catalog["missing_executable"], "prompts": 0}
    invalid = [v for k, v in catalog.items() if k.startswith(("invalid_catalog", "browser"))]
    results["invalid_catalog"] = {"disposition": "invalid_catalog" if set(invalid) == {"invalid_catalog"} else "accepted",
                                  "prompts": 0, "controls": catalog}
    live, launched, actual_missing = live_controls(ctx.private_dir, ctx.environ)
    planned_prompts = {n: (len(SCENARIOS[n][2]) if n in SCENARIOS else 0) for n in plan["scenarios"]}
    planned_prompts.update(budget_exhaustion=1, session_load_replay=1, selection_change=2, direct_mcp_control=0,
                           missing_executable=0, invalid_catalog=0, process_death=1)
    rows, errors = {}, []
    trace_text = json.dumps([r.get("sent", []) for r in results.values()])
    redacted = harness.secret not in trace_text and str(ctx.repo_root) not in trace_text
    for name, required in plan["scenarios"].items():
        result = results[name]
        ok = result["disposition"] == required
        prompts_ok = result.get("prompts", 0) == planned_prompts[name]
        bounded = result.get("shutdown", {"bounded": True})["bounded"]
        rows[name] = {"required": required, "observed": result["disposition"], "ok": ok, "prompts": result.get("prompts", 0),
                      "planned_prompts": planned_prompts[name], "shutdown_bounded": bounded,
                      "baseline_accepts": [t.get("baseline_accepts", False) for t in result.get("turns", [])],
                      "scores": [{k: t.get(k, "n/a") for k in ("disposition", "invocation", "oracle", "final")}
                                 for t in result.get("turns", [])]}
        if not (ok and prompts_ok and bounded):
            errors.append("%s: required %s, observed %s, prompts %s/%s, bounded %s" % (
                name, required, result["disposition"], result.get("prompts", 0), planned_prompts[name], bounded))
    live_ok = all(v["refused"] for v in live.values()) and not launched
    if not live_ok:
        errors.append("a live control started or failed to refuse")
    if not redacted:
        errors.append("stored traces contain a secret or repository path")
    baseline_wrong = sorted(n for n, r in rows.items() if r["required"] != "verified" and any(r["baseline_accepts"]))
    usage = {n: [{k: ("unknown" if v is None else v) for k, v in u.items()} for u in results[n].get("usage", [])]
             for n in ("three_turn_v3", "three_turn_v2", "budget_exhaustion")}
    info_kinds = sorted({k.get("kind", "v2_metadata" if "v2_metadata" in k else "unknown")
                         for n in ("three_turn_v3", "three_turn_v2") for k in results[n].get("info", [])})
    metrics = {
        "scenarios": rows, "live_controls": live, "sentinel_launched": int(launched),
        "baseline_wrongly_accepts": baseline_wrong, "redaction_ok": redacted,
        "usage_observed": usage, "session_info_kinds": info_kinds,
        "subcohorts": {"direct_mcp": {"evidence_type": "direct MCP", "disposition": results["direct_mcp_control"]["disposition"],
                                      "turns": len(results["direct_mcp_control"]["turns"])},
                       "scripted_acp": {"evidence_type": "scripted", "scenarios": len(rows) - 3}},
        "live_kiro": "NOT RUN", "live_missing_prerequisites": actual_missing,
        "credits": None, "missing_reasons": {"credits": "no live Kiro session; scripted usage values are synthetic"},
        "errors": errors,
    }
    limitations = [
        "Scripted ACP evidence validates client mechanics only. Kiro V2 and V3 extension shapes follow documented "
        "names and were not observed from a live engine.",
        "The MCP server definition passed in session/new exposes its config path to the agent. A live agent with "
        "file tools could read it, so fixture isolation is unverified for live runs.",
        "Automatic configuration upgrades by the Kiro CLI were not checked against current documentation offline. "
        "The live adapter requires a dedicated workspace and an approval record before any launch.",
        "Browser integration is untested. Only the local backend client exists here.",
    ]
    status = "FAIL" if errors else "PASS"
    return Outcome(status=status, evidence_type="scripted", metrics=metrics, limitations=limitations,
                   evidence_md=render(rows, live, metrics), live_status="NOT RUN",
                   private_files={"scenarios.json": dumps(redact(results, (harness.secret,),
                                                                 ((str(ctx.private_dir), "$PRIVATE"),
                                                                  (str(ctx.repo_root), "$REPO"))))},
                   inputs={"run/00-bootstrap/summary.json": boot.record["files"]["summary.json"]})


def render(rows, live, metrics):
    lines = ["", "## Scenario dispositions", "", "| Scenario | Required | Observed | Prompts | Bounded shutdown | "
             "Canary baseline accepted |", "|---|---|---|---:|---|---|"]
    for name, r in rows.items():
        lines.append("| %s | %s | %s | %d/%d | %s | %s |" % (name, r["required"], r["observed"], r["prompts"],
                                                            r["planned_prompts"], r["shutdown_bounded"],
                                                            r["baseline_accepts"] or "-"))
    lines += ["", "Turn scores (invocation, oracle, final answer) are in `summary.json` per scenario.",
              "", "## Live adapter", "", "Live Kiro NOT RUN. Missing prerequisites in this environment: %s." % (
                  "; ".join(metrics["live_missing_prerequisites"])),
              "Live controls: %s. Sentinel launches: %d." % (
                  ", ".join("%s %s" % (k, "refused" if v["refused"] else "STARTED") for k, v in live.items()),
                  metrics["sentinel_launched"]),
              "", "Canary-rule baseline would have accepted these non-verified scenarios: %s." % (
                  ", ".join(metrics["baseline_wrongly_accepts"]) or "none"),
              "Session info kinds observed from the scripted engines: %s." % ", ".join(metrics["session_info_kinds"]),
              "", "## Manual pilot prerequisites", "",
              "An operator must supply an approved absolute `KIRO_BIN`, an approval record listing it with the ACP "
              "arguments, confirmation of existing organization sign-in, a frozen Stage 13 pilot plan digest, a "
              "positive finite `LIVE_BUDGET_CREDITS` and the demo-only inventory, then run the adapter with `--live`."]
    if metrics["errors"]:
        lines += ["", "## Failed checks", ""] + ["- %s" % e for e in metrics["errors"]]
    return "\n".join(lines) + "\n"
