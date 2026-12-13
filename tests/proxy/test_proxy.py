"""Drive proxy/kiro_mcp_proxy.py over stdio JSON-RPC against fake upstream servers."""
import json
import os
import runpy
import stat
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PROXY = ROOT / "proxy" / "kiro_mcp_proxy.py"
FAKE = Path(__file__).resolve().parent / "fake_upstream.py"


class Session:
    def __init__(self, cfg, tmp_path, env=None, extra_args=()):
        self.tmp = tmp_path
        self.cfg_path = tmp_path / "proxy.json"
        self.cfg_path.write_text(json.dumps(cfg))
        e = dict(os.environ)
        e.update(env or {})
        self.proc = subprocess.Popen(
            [sys.executable, str(PROXY), "--config", str(self.cfg_path), *extra_args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=e)
        self.n = 0

    def send(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self.n += 1
            msg["id"] = self.n
        self.proc.stdin.write(json.dumps(msg) + "\n")
        self.proc.stdin.flush()
        return msg.get("id")

    def read(self):
        line = self.proc.stdout.readline()
        assert line, "proxy closed stdout; stderr=" + self.proc.stderr.read()
        return json.loads(line)

    def rpc(self, method, params=None):
        rid = self.send(method, params)
        msg = self.read()
        assert msg["id"] == rid
        return msg

    def call(self, name, args=None):
        return self.rpc("tools/call", {"name": name, "arguments": args or {}})

    def text(self, name, args=None):
        res = self.call(name, args)["result"]
        return res["content"][0]["text"], res

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except Exception:
            self.proc.kill()


def make_cfg(tmp_path, policy=None, upstream=None):
    log = tmp_path / "upstream.jsonl"
    up = {"command": sys.executable, "args": [str(FAKE)], "env": {"FAKE_UPSTREAM_LOG": str(log)}}
    up.update(upstream or {})
    pol = {"spill_dir": str(tmp_path / "spill")}
    pol.update(policy or {})
    return {"upstreams": {"fake": up}, "policy": pol}, log


def upstream_calls(log):
    if not log.exists():
        return []
    return [json.loads(l) for l in log.read_text().splitlines()]


@pytest.fixture
def start(tmp_path):
    sessions = []

    def _start(policy=None, upstream=None, env=None, extra_args=(), cfg=None):
        c, log = make_cfg(tmp_path, policy, upstream)
        s = Session(cfg or c, tmp_path, env, extra_args)
        sessions.append(s)
        init = s.rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                    "clientInfo": {"name": "t", "version": "0"}})
        assert init["result"]["protocolVersion"] == "2024-11-05"
        s.send("notifications/initialized", notify=True)
        s.log = log
        return s

    yield _start
    for s in sessions:
        s.close()


def test_initialize_ping_list_prefixed_and_trimmed(start):
    s = start(policy={"max_description_chars": 40})
    assert s.rpc("ping")["result"] == {}
    tools = {t["name"]: t for t in s.rpc("tools/list")["result"]["tools"]}
    assert "fake__list_items" in tools and "describe_fake" in tools
    assert len(tools["fake__list_items"]["description"]) == 40
    assert tools["fake__list_items"]["description"].endswith("...")
    prop = tools["fake__list_items"]["inputSchema"]["properties"]["per_page"]
    assert len(prop["description"]) == 40
    assert tools["fake__get_one"]["description"] == "small"


def test_clamp_per_page_forwarded_to_upstream(start):
    s = start(policy={"max_per_page": 7, "max_rows": 1000})
    s.call("fake__list_items", {"per_page": 500})
    s.call("fake__list_items", {})  # cap injected because schema declares per_page
    s.call("fake__list_items", {"per_page": 3})
    got = [c["arguments"] for c in upstream_calls(s.log)]
    assert got == [{"per_page": 7}, {"per_page": 7}, {"per_page": 3}]


def test_row_cap_footer_counts(start):
    s = start(policy={"max_rows": 5, "max_per_page": 100})
    text, _ = s.text("fake__list_items", {"per_page": 30})
    body = text.split("\n[kiro-mcp-proxy]")[0]
    data = json.loads(body)
    assert len(data["items"]) == 5
    assert data["total"] == 1000
    assert "showing 5 of 30 rows (25 omitted)" in text


def test_bare_array_rows_capped(start):
    s = start(policy={"max_rows": 10})
    text, _ = s.text("fake__bare_array")
    assert len(json.loads(text.split("\n[kiro-mcp-proxy]")[0])) == 10
    assert "showing 10 of 50 rows (40 omitted)" in text


def test_aggregates_present_when_over_max_rows(start):
    s = start(policy={"max_rows": 10})
    text, _ = s.text("fake__bare_array")
    line = [l for l in text.splitlines() if "aggregate over all rows" in l][0]
    agg = json.loads(line.split("aggregate over all rows: ")[1].split("; full output")[0])
    assert agg["count"] == 50
    assert agg["columns"]["id"] == {"distinct": 50, "min": 0, "max": 49}
    assert agg["columns"]["name"] == {"distinct": 7}
    assert agg["columns"]["score"]["max"] == 49 * 1.5


def test_small_result_untouched(start):
    s = start()
    text, res = s.text("fake__get_one")
    assert text == "one" and "isError" not in res


def test_char_cap_marker_and_spill_file(start, tmp_path):
    s = start(policy={"max_chars": 1000, "truncation_marker": "<<CUT>>"})
    text, _ = s.text("fake__big_text")
    first, footer = text.split("\n<<CUT>>\n")
    assert first == "x" * 1000
    assert "output cut to 1000 of 200000 chars" in footer
    path = footer.split("full output saved to ")[1].split(" (read")[0]
    p = Path(path)
    assert p.parent == tmp_path / "spill"
    assert p.read_text() == "x" * 200000
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    if os.name == "posix":
        assert stat.S_IMODE(p.parent.stat().st_mode) == 0o700


def test_default_spill_dir_under_tempdir(start, tmp_path):
    s = start(policy={"max_chars": 100, "spill_dir": ""}, env={"TMPDIR": str(tmp_path)})
    text, _ = s.text("fake__big_text")
    path = text.split("full output saved to ")[1].split(" (read")[0]
    assert Path(path).parent.parent == tmp_path
    assert Path(path).parent.name.startswith("kiro-mcp-proxy-")


def test_schema_first_describe(start):
    s = start(policy={"max_per_page": 100})
    text, _ = s.text("describe_fake", {"tool": "fake__list_items", "arguments": {"per_page": 12}})
    info = json.loads(text.split("\n[kiro-mcp-proxy]")[0])
    assert info["row_count"] == 12
    assert info["columns"] == {"id": "number", "name": "string", "score": "number"}
    assert "n3" not in text.split("\n[kiro-mcp-proxy]")[0]


def test_schema_only_override_by_tool_pattern(start):
    s = start(policy={"max_rows": 100, "tool_overrides": {"fake__bare_*": {"schema_only": True}}})
    text, _ = s.text("fake__bare_array")
    assert json.loads(text.split("\n[kiro-mcp-proxy]")[0])["row_count"] == 50


def test_tool_override_changes_max_rows(start):
    s = start(policy={"max_rows": 40, "tool_overrides": {"bare_array": {"max_rows": 2}}})
    text, _ = s.text("fake__bare_array")
    assert "showing 2 of 50 rows (48 omitted)" in text


def test_allow_and_deny_lists_deny_wins(start):
    s = start(upstream={"allow_tools": ["list_items", "drop_table", "get_one"], "deny_tools": ["drop_*"]})
    names = {t["name"] for t in s.rpc("tools/list")["result"]["tools"]}
    assert "fake__list_items" in names and "fake__get_one" in names
    assert "fake__drop_table" not in names and "fake__big_text" not in names
    err = s.call("fake__drop_table")
    assert err["error"]["code"] == -32602
    assert upstream_calls(s.log) == []


def test_redaction(start):
    s = start(policy={"redact_patterns": ["ghp_[A-Za-z0-9]+"]})
    text, _ = s.text("fake__secret_tool")
    assert text == "ok token=[REDACTED] done"


def test_error_result_passed_through(start):
    s = start()
    text, res = s.text("fake__error_tool")
    assert res["isError"] is True and text == "boom"


def test_unknown_tool_and_method_errors_preserve_ids(start):
    s = start()
    r = s.call("fake__nope")
    assert r["id"] == s.n and r["error"]["code"] == -32602
    r = s.rpc("resources/list")
    assert r["id"] == s.n and r["error"]["code"] == -32601


def test_upstream_timeout_is_error_result(start):
    s = start(policy={"request_timeout_s": 1})
    t0 = time.time()
    text, res = s.text("fake__slow_tool", {"seconds": 5})
    assert res["isError"] is True and "timed out" in text
    assert time.time() - t0 < 4
    # proxy still alive
    assert s.rpc("ping")["result"] == {}


def test_upstream_crash_is_error_and_restarts(start):
    s = start()
    text, res = s.text("fake__crash_tool")
    assert res["isError"] is True and "fake" in text
    text, res = s.text("fake__get_one")  # upstream is restarted on next call
    assert text == "one" and "isError" not in res


def test_concurrent_calls_overlap_and_ids_match(start):
    s = start(policy={"request_timeout_s": 20})
    s.rpc("tools/list")
    t0 = time.time()
    ids = [s.send("tools/call", {"name": "fake__slow_tool", "arguments": {"seconds": 1}}),
           s.send("tools/call", {"name": "fake__get_one", "arguments": {}})]
    first, second = s.read(), s.read()
    # the fast call is answered while the slow one is still running
    assert first["id"] == ids[1]
    assert second["id"] == ids[0]
    assert time.time() - t0 < 5


def test_env_expansion_in_config(start, tmp_path):
    cfg, log = make_cfg(tmp_path)
    cfg["upstreams"]["fake"]["env"]["FAKE_UPSTREAM_LOG"] = "${PROXY_TEST_LOG}"
    cfg["policy"]["max_per_page"] = 4
    s = start(cfg=cfg, env={"PROXY_TEST_LOG": str(log)})
    s.call("fake__list_items", {"per_page": 99})
    assert upstream_calls(log)[0]["arguments"] == {"per_page": 4}


def test_config_path_from_env_var(tmp_path):
    cfg, _ = make_cfg(tmp_path)
    path = tmp_path / "c.json"
    path.write_text(json.dumps(cfg))
    env = dict(os.environ, KIRO_MCP_PROXY_CONFIG=str(path))
    p = subprocess.run([sys.executable, str(PROXY)], input=json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n",
        capture_output=True, text=True, env=env, timeout=30)
    names = [t["name"] for t in json.loads(p.stdout.splitlines()[0])["result"]["tools"]]
    assert "fake__get_one" in names


def test_stats_file_records_raw_and_returned(start, tmp_path):
    stats = tmp_path / "stats.jsonl"
    s = start(policy={"max_chars": 1000}, extra_args=("--stats-file", str(stats)))
    s.call("fake__big_text")
    s.call("fake__get_one")
    s.close()
    rec = [json.loads(l) for l in stats.read_text().splitlines()]
    assert rec[0]["tool"] == "fake__big_text"
    assert rec[0]["raw_chars"] == 200000 and rec[0]["truncated"] is True
    assert 1000 <= rec[0]["returned_chars"] < 1400
    assert rec[1] == dict(rec[1], tool="fake__get_one", raw_chars=3, returned_chars=3, truncated=False)


def test_stdout_only_jsonrpc_and_logs_on_stderr(start):
    s = start()
    s.rpc("tools/list")
    s.call("fake__crash_tool")
    s.close()
    assert s.proc.stdout.read() == ""  # every stdout line was consumed as JSON-RPC by read()
    assert "kiro-mcp-proxy" in s.proc.stderr.read()


def test_http_upstream(tmp_path):
    seen = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((body.get("method"), self.headers.get("Authorization")))
            if "id" not in body:
                self.send_response(202)
                self.end_headers()
                return
            m = body["method"]
            if m == "initialize":
                res = {"protocolVersion": "2025-06-18", "capabilities": {}, "serverInfo": {"name": "h", "version": "0"}}
            elif m == "tools/list":
                res = {"tools": [{"name": "rows", "description": "r", "inputSchema": {"type": "object"}}]}
            else:
                res = {"content": [{"type": "text", "text": json.dumps([{"a": i} for i in range(30)])}]}
            data = ("event: message\ndata: " + json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": res}) + "\n\n").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    cfg = {"upstreams": {"web": {"url": "http://127.0.0.1:%d/mcp" % srv.server_port,
                                 "headers": {"Authorization": "Bearer ${PROXY_TEST_TOKEN}"}}},
           "policy": {"max_rows": 4, "spill_dir": str(tmp_path / "spill")}}
    s = Session(cfg, tmp_path, env={"PROXY_TEST_TOKEN": "tok"})
    try:
        s.rpc("initialize", {"protocolVersion": "2025-06-18"})
        text, _ = s.text("web__rows")
        assert "showing 4 of 30 rows (26 omitted)" in text
        assert all(auth == "Bearer tok" for _, auth in seen)
    finally:
        s.close()
        srv.shutdown()


def test_help_and_stdlib_only():
    p = subprocess.run([sys.executable, str(PROXY), "--help"], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0 and "--config" in p.stdout
    import ast
    tree = ast.parse(PROXY.read_text())
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods.update(a.name.split(".")[0] for a in n.names)
        elif isinstance(n, ast.ImportFrom):
            mods.add(n.module.split(".")[0])
    assert mods <= set(sys.stdlib_module_names)


def test_no_em_dash_in_proxy_files():
    for f in (PROXY, FAKE, Path(__file__)):
        assert "\u2014" not in f.read_text()


def test_describe_refuses_tool_without_read_only_hint(start):
    s = start()
    res = s.call("describe_fake", {"tool": "fake__echo_args", "arguments": {"a": 1}})["result"]
    assert res["isError"] is True
    assert "not marked read-only" in res["content"][0]["text"]
    assert upstream_calls(s.log) == []


def test_describe_allow_tools_pattern_permits_tool(start):
    s = start(policy={"describe_allow_tools": ["echo_*"]})
    text, res = s.text("describe_fake", {"tool": "fake__echo_args", "arguments": {"a": 1}})
    assert not res.get("isError")
    assert len(upstream_calls(s.log)) == 1


def test_structured_content_is_redacted_and_row_capped(start):
    s = start(policy={"max_rows": 5, "redact_patterns": ["ghp_[A-Za-z0-9]+"]})
    res = s.call("fake__structured")["result"]
    assert "structuredContent" not in res
    text = res["content"][0]["text"]
    assert "ghp_ABCDEF123456" not in text
    assert "showing 5 of 50 rows" in text


def test_structured_content_small_is_kept(start):
    s = start(policy={"max_rows": 100})
    res = s.call("fake__structured")["result"]
    assert len(res["structuredContent"]["items"]) == 50


def test_oversized_non_text_block_is_withheld(start):
    s = start(policy={"max_chars": 1000})
    res = s.call("fake__image")["result"]
    assert res["content"][0]["type"] == "text"
    assert "withheld" in res["content"][0]["text"]


def test_non_ascii_stdin_survives_with_legacy_console_encoding(tmp_path):
    cfg, _ = make_cfg(tmp_path)
    path = tmp_path / "proxy.json"
    path.write_text(json.dumps(cfg))
    env = dict(os.environ, PYTHONIOENCODING="latin-1", PYTHONUTF8="0")
    proc = subprocess.Popen([sys.executable, str(PROXY), "--config", str(path)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
    word = "caf\u00e9 \u65e5\u672c"
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "fake__echo_args", "arguments": {"q": word}}}]
    out, _ = proc.communicate("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in msgs).encode("utf-8"), timeout=30)
    assert b"\r\n" not in out
    last = json.loads(out.decode("utf-8").splitlines()[-1])
    assert json.loads(last["result"]["content"][0]["text"]) == {"q": word}


def test_event_telemetry_separates_request_clamp_and_response_bound(start, tmp_path):
    events = tmp_path / "events.jsonl"
    s = start(policy={"max_chars": 1000}, extra_args=("--events-file", str(events)))
    s.call("fake__list_items")
    s.call("fake__list_items", {"per_page": 5})
    s.call("fake__big_text")
    s.close()
    records = [json.loads(line) for line in events.read_text().splitlines()]
    if os.name == "posix":
        assert events.stat().st_mode & 0o777 == 0o600
    completed = [record for record in records if record["event"] == "completed"]
    assert len(completed) == 3
    assert completed[0]["page_size_state"] == "omitted_injected"
    assert completed[0]["effective_page_size"] == 20
    assert completed[0]["fetched_rows"] == 20
    assert completed[0]["source_reported_total"] == 1000
    assert completed[0]["coverage"] == "partial"
    assert completed[0]["raw_chars"] == completed[0]["returned_chars"] == 829
    assert completed[1]["page_size_state"] == "preserved"
    assert completed[1]["effective_page_size"] == 5
    assert completed[2]["truncated"] is True
    assert {record["call_id"] for record in records if record["event"] == "issued"} == {record["call_id"] for record in completed}


def test_total_without_terminal_marker_is_not_complete(tmp_path):
    module = runpy.run_path(str(PROXY))
    cfg = {"upstreams": {}, "policy": dict(module["DEFAULT_POLICY"])}
    proxy = module["Proxy"](cfg)
    result = {"content": [{"type": "text", "text": json.dumps({"items": [{"id": 1}], "total": 1})}]}
    observed = proxy.response_observation(result, cfg["policy"])
    assert observed["source_reported_total"] == 1
    assert observed["fetched_rows"] == 1
    assert observed["terminal_evidence"] is False
    assert observed["continuation_present"] is None


@pytest.mark.skipif(os.name != "posix", reason="POSIX symlink and ownership semantics")
def test_private_telemetry_rejects_symlink_redirection(tmp_path):
    module = runpy.run_path(str(PROXY))
    target = tmp_path / "target.jsonl"
    target.write_text("original\n")
    link = tmp_path / "events.jsonl"
    link.symlink_to(target)
    with pytest.raises(OSError, match="non-symlink"):
        module["append_private_jsonl"](str(link), "forged")
    assert target.read_text() == "original\n"
