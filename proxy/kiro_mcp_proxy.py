#!/usr/bin/env python3
"""kiro-mcp-proxy: a bounding MCP proxy for Kiro (stdlib only, Python 3.8+).

Kiro launches this script as a stdio MCP server. The proxy starts the
upstream MCP servers named in a config file (stdio subprocesses or HTTP
endpoints), re-exposes their tools as <upstream>__<tool>, and bounds every
result before it reaches the model:

  * clamps per_page/limit/page_size/top style arguments before forwarding
  * keeps the first max_rows rows of list-like JSON and reports the omitted count
  * adds per-column aggregates when a list is over max_rows
  * hard-caps characters, spilling the full output to a 0600 file
  * redacts configured regex patterns
  * trims tool descriptions and applies allow/deny lists
  * offers describe_<upstream> for a schema-first view of a result

Logs go to stderr only. stdout carries MCP JSON-RPC, one message per line.
Token figures in the stats file are a rough chars/4 estimate, not billing.

Limits: HTTP upstreams support static headers only. OAuth is not supported.
"""
import argparse
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
import shutil
import stat
import threading
import time
import urllib.error
import urllib.request

VERSION = "0.1.0"
SEP = "__"
DEFAULT_PROTOCOL = "2025-06-18"

DEFAULT_POLICY = {
    "max_chars": 20000,
    "max_rows": 20,
    "max_per_page": 20,
    "max_description_chars": 0,  # 0 disables trimming
    "truncation_marker": "[...truncated by kiro-mcp-proxy...]",
    "spill_dir": "",  # empty means <tempdir>/kiro-mcp-proxy-<uid>
    "request_timeout_s": 60,
    "describe_tools": True,
    # describe_<upstream> only runs tools annotated readOnlyHint=true or matching these patterns
    "describe_allow_tools": [],
    "schema_only": False,
    "drop_structured_content": False,
    "redact_patterns": [],
    "clamp_args": ["per_page", "perpage", "limit", "page_size", "pagesize", "top",
                   "max_results", "maxresults", "page_limit"],
    "row_keys": ["rows", "items", "results", "records", "data", "nodes", "values"],
}

_ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def log(msg):
    sys.stderr.write("[kiro-mcp-proxy] %s\n" % msg)
    sys.stderr.flush()


def append_private_jsonl(path, line):
    path = os.path.abspath(path)
    parent = os.path.dirname(path) or "."
    parent_fd = None
    try:
        if os.name == "posix":
            if not hasattr(os, "O_NOFOLLOW"):
                raise OSError("telemetry requires no-follow file opens")
            parent_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            parent_stat = os.fstat(parent_fd)
            if parent_stat.st_uid != os.getuid():
                raise OSError("telemetry parent is not owned by current user")
            if stat.S_IMODE(parent_stat.st_mode) & 0o077:
                raise OSError("telemetry parent must be private (0700 or stricter)")
            # Pin writes to the directory we checked, even if its pathname moves.
            path = os.path.basename(path)
        elif not stat.S_ISDIR(os.stat(parent, follow_symlinks=False).st_mode):
            raise OSError("telemetry parent is not a directory")
        try:
            existing = os.stat(path, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            existing = None
        if existing is not None and not stat.S_ISREG(existing.st_mode):
            raise OSError("telemetry path must be a regular non-symlink file")
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        if os.name == "posix":
            flags |= os.O_NOFOLLOW | os.O_NONBLOCK
        descriptor = os.open(path, flags, 0o600, dir_fd=parent_fd)
        try:
            opened = os.fstat(descriptor)
            if not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1:
                raise OSError("telemetry requires a regular file with one link")
            if existing is not None and not os.path.samestat(existing, opened):
                raise OSError("telemetry file changed while opening")
            if os.name == "posix":
                if opened.st_uid != os.getuid():
                    raise OSError("telemetry file is not owned by current user")
                os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "a", encoding="utf-8", closefd=False) as fh:
                fh.write(line + "\n")
        finally:
            os.close(descriptor)
    finally:
        if parent_fd is not None:
            os.close(parent_fd)


# ---------------------------------------------------------------- config

def expand_env(value):
    """Expand ${VAR} in every string of a JSON structure. Missing vars become ''."""
    if isinstance(value, str):
        def sub(m):
            got = os.environ.get(m.group(1))
            if got is None:
                log("warning: environment variable %s is not set" % m.group(1))
                return ""
            return got
        return _ENV_RE.sub(sub, value)
    if isinstance(value, list):
        return [expand_env(v) for v in value]
    if isinstance(value, dict):
        return {k: expand_env(v) for k, v in value.items()}
    return value


def load_config(path):
    with open(path, "r", encoding="utf-8") as fh:
        raw = json.load(fh)
    cfg = expand_env(raw)
    policy = dict(DEFAULT_POLICY)
    policy.update(cfg.get("policy") or {})
    cfg["policy"] = policy
    cfg.setdefault("upstreams", {})
    if isinstance(cfg["upstreams"], list):
        cfg["upstreams"] = {u["name"]: u for u in cfg["upstreams"]}
    for name in cfg["upstreams"]:
        if SEP in name or not name:
            raise ValueError("upstream name %r must be non-empty and not contain %r" % (name, SEP))
    return cfg


def policy_for(base, tool_name, bare_name, overrides):
    """Merge base policy with every tool_overrides pattern matching the tool."""
    pol = dict(base)
    for pattern, extra in (overrides or {}).items():
        if fnmatch.fnmatchcase(tool_name, pattern) or fnmatch.fnmatchcase(bare_name, pattern):
            pol.update(extra)
    return pol


# ---------------------------------------------------------------- upstreams

class UpstreamError(Exception):
    pass


class StdioUpstream(object):
    def __init__(self, name, spec, timeout):
        self.name = name
        self.spec = spec
        self.timeout = timeout
        self.proc = None
        self.lock = threading.Lock()
        self.write_lock = threading.Lock()
        self.pending = {}
        self.next_id = 1
        self.dead = False
        self.ready = False
        self.ensure_lock = threading.Lock()

    def _start(self):
        # shutil.which resolves .cmd/.exe shims (npx.cmd) that CreateProcess cannot find by bare name
        exe = shutil.which(self.spec["command"]) or self.spec["command"]
        cmd = [exe] + list(self.spec.get("args") or [])
        env = dict(os.environ)
        env.update({k: str(v) for k, v in (self.spec.get("env") or {}).items()})
        try:
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=sys.stderr,
                env=env, bufsize=0)
        except OSError as exc:
            raise UpstreamError("cannot start %s: %s" % (cmd[0], exc))
        self.dead = False
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()

    def _reader(self, proc):
        buf = proc.stdout
        while True:
            line = buf.readline()
            if not line:
                break
            try:
                msg = json.loads(line.decode("utf-8", "replace"))
            except ValueError:
                log("%s: non-JSON line on upstream stdout ignored" % self.name)
                continue
            if not isinstance(msg, dict):
                continue
            if "method" in msg and "id" in msg:
                # server-to-client request: not supported by the proxy
                self._send({"jsonrpc": "2.0", "id": msg["id"],
                            "error": {"code": -32601, "message": "not supported by proxy"}})
            elif "id" in msg and ("result" in msg or "error" in msg):
                with self.lock:
                    slot = self.pending.get(msg["id"])
                if slot:
                    slot["msg"] = msg
                    slot["event"].set()
        with self.lock:
            if proc is self.proc:  # a replaced process must not mark its successor dead
                self.dead = True
            for slot in self.pending.values():
                slot["event"].set()

    def _send(self, msg):
        data = (json.dumps(msg) + "\n").encode("utf-8")
        with self.write_lock:
            try:
                self.proc.stdin.write(data)
                self.proc.stdin.flush()
            except (OSError, ValueError):
                raise UpstreamError("upstream %s closed its stdin" % self.name)

    def _ensure(self):
        # serialize restart and handshake so concurrent calls cannot start two processes
        with self.ensure_lock:
            with self.lock:
                need = self.proc is None or self.dead or self.proc.poll() is not None
                if need:
                    self.ready = False
            if need:
                self._start()
            if not self.ready:
                self._handshake()

    def _handshake(self):
        self._raw_request("initialize", {
            "protocolVersion": DEFAULT_PROTOCOL, "capabilities": {},
            "clientInfo": {"name": "kiro-mcp-proxy", "version": VERSION}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.ready = True

    def _raw_request(self, method, params):
        with self.lock:
            rid = self.next_id
            self.next_id += 1
            slot = {"event": threading.Event(), "msg": None}
            self.pending[rid] = slot
        try:
            self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
            if not slot["event"].wait(self.timeout):
                raise UpstreamError("upstream %s timed out after %ss on %s" % (self.name, self.timeout, method))
            if slot["msg"] is None:
                raise UpstreamError("upstream %s exited before answering %s" % (self.name, method))
            msg = slot["msg"]
        finally:
            with self.lock:
                self.pending.pop(rid, None)
        if "error" in msg:
            err = msg["error"] or {}
            raise UpstreamError("upstream %s error %s: %s" % (self.name, err.get("code"), err.get("message")))
        return msg.get("result") or {}

    def request(self, method, params=None):
        self._ensure()
        return self._raw_request(method, params)

    def close(self):
        p = self.proc
        if p and p.poll() is None:
            try:
                p.stdin.close()
            except OSError:
                pass
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()


class HttpUpstream(object):
    """Streamable HTTP upstream with static headers. No OAuth."""

    def __init__(self, name, spec, timeout):
        self.name = name
        self.spec = spec
        self.timeout = timeout
        self.session = None
        self.next_id = 1
        self.lock = threading.Lock()
        self.ready = False

    def _post(self, body):
        headers = {"Content-Type": "application/json",
                   "Accept": "application/json, text/event-stream"}
        headers.update({k: str(v) for k, v in (self.spec.get("headers") or {}).items()})
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(self.spec["url"], data=json.dumps(body).encode("utf-8"),
                                     headers=headers, method="POST")
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            raise UpstreamError("upstream %s HTTP %s" % (self.name, exc.code))
        except (urllib.error.URLError, OSError) as exc:
            raise UpstreamError("upstream %s unreachable: %s" % (self.name, exc))
        with resp:
            sid = resp.headers.get("Mcp-Session-Id")
            if sid:
                self.session = sid
            ctype = resp.headers.get("Content-Type", "")
            payload = resp.read().decode("utf-8", "replace")
        if "id" not in body:
            return None
        if "text/event-stream" in ctype:
            for block in payload.split("\n\n"):
                data = "\n".join(l[5:].strip() for l in block.splitlines() if l.startswith("data:"))
                if not data:
                    continue
                try:
                    msg = json.loads(data)
                except ValueError:
                    continue
                if isinstance(msg, dict) and msg.get("id") == body["id"]:
                    return msg
            raise UpstreamError("upstream %s sent no response in event stream" % self.name)
        try:
            return json.loads(payload)
        except ValueError:
            raise UpstreamError("upstream %s returned non-JSON" % self.name)

    def _rpc(self, method, params):
        with self.lock:
            rid = self.next_id
            self.next_id += 1
        msg = self._post({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
        if "error" in msg:
            err = msg["error"] or {}
            raise UpstreamError("upstream %s error %s: %s" % (self.name, err.get("code"), err.get("message")))
        return msg.get("result") or {}

    def request(self, method, params=None):
        if not self.ready:
            self._rpc("initialize", {"protocolVersion": DEFAULT_PROTOCOL, "capabilities": {},
                                     "clientInfo": {"name": "kiro-mcp-proxy", "version": VERSION}})
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
            self.ready = True
        return self._rpc(method, params)

    def close(self):
        pass


# ---------------------------------------------------------------- bounding

def _type_name(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    return "object"


def find_rows(data, row_keys):
    """Return (rows, setter) for list-like JSON, or (None, None)."""
    if isinstance(data, list):
        return data, lambda new: new
    if isinstance(data, dict):
        for key in row_keys:
            if isinstance(data.get(key), list):
                def setter(new, key=key):
                    out = dict(data)
                    out[key] = new
                    return out
                return data[key], setter
    return None, None


def schema_of(rows):
    cols = {}
    for row in rows:
        if isinstance(row, dict):
            for k, v in row.items():
                cols.setdefault(k, set()).add(_type_name(v))
    return {k: "|".join(sorted(v)) for k, v in cols.items()}


def aggregate(rows, max_cols=30):
    """Count plus per-column distinct counts and numeric min/max."""
    dict_rows = [r for r in rows if isinstance(r, dict)]
    out = {"count": len(rows)}
    if len(dict_rows) != len(rows) or not dict_rows:
        return out
    cols = {}
    for k in list(schema_of(dict_rows))[:max_cols]:
        vals = [r.get(k) for r in dict_rows if k in r]
        distinct = len(set(json.dumps(v, sort_keys=True) for v in vals))
        info = {"distinct": distinct}
        nums = [v for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if nums and len(nums) == len([v for v in vals if v is not None]):
            info["min"] = min(nums)
            info["max"] = max(nums)
        cols[k] = info
    out["columns"] = cols
    return out


def default_spill_dir():
    try:
        who = str(os.getuid())
    except AttributeError:  # Windows: temp dir is already per user
        who = os.environ.get("USERNAME", "user")
    return os.path.join(tempfile.gettempdir(), "kiro-mcp-proxy-" + who)


def spill(text, spill_dir):
    base = spill_dir or default_spill_dir()
    try:
        os.makedirs(base, mode=0o700, exist_ok=True)
        if hasattr(os, "getuid"):
            st = os.stat(base)
            if st.st_uid != os.getuid() or st.st_mode & 0o077:
                log("spill dir %s is not private to this user; not writing" % base)
                return None
        path = os.path.join(base, "out-%d-%s.txt" % (int(time.time() * 1000), uuid.uuid4().hex[:12]))
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path
    except OSError as exc:
        log("spill failed: %s" % exc)
        return None


def bound_text(text, pol):
    """Bound one text block. Returns (new_text, truncated)."""
    for pat in pol["redact_patterns"]:
        try:
            text = re.sub(pat, "[REDACTED]", text)
        except re.error:
            log("invalid redact pattern ignored: %r" % pat)
    original = text
    notes = []
    changed = False
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    rows, setter = find_rows(data, pol["row_keys"]) if data is not None else (None, None)
    if rows is not None and pol["schema_only"]:
        info = {"row_count": len(rows), "columns": schema_of(rows)}
        text = json.dumps(info)
        notes.append("schema only: rows withheld")
        changed = True
    elif rows is not None and len(rows) > pol["max_rows"]:
        total = len(rows)
        keep = rows[:pol["max_rows"]]
        text = json.dumps(setter(keep))
        notes.append("showing %d of %d rows (%d omitted)" % (len(keep), total, total - len(keep)))
        agg = aggregate(rows)
        if "columns" in agg:
            notes.append("aggregate over all rows: " + json.dumps(agg))
        changed = True
    if len(text) > pol["max_chars"]:
        notes.append("output cut to %d of %d chars" % (pol["max_chars"], len(text)))
        text = text[:pol["max_chars"]] + "\n" + pol["truncation_marker"]
        changed = True
    if changed:
        path = spill(original, pol["spill_dir"])
        if path:
            notes.append("full output saved to %s (read it with a file tool)" % path)
        text = text + "\n[kiro-mcp-proxy] " + "; ".join(notes)
    return text, changed


def bound_result(result, pol):
    """Bound an MCP tools/call result. Returns (result, raw_chars, returned_chars, truncated)."""
    out = dict(result)
    raw = returned = 0
    truncated = False
    content = []
    has_text = False
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
            has_text = True
            raw += len(item["text"])
            new, ch = bound_text(item["text"], pol)
            truncated = truncated or ch
            returned += len(new)
            content.append(dict(item, text=new))
        else:
            # image, audio, resource and unknown blocks: pass through only when small
            size = len(json.dumps(item))
            raw += size
            if size > pol["max_chars"]:
                truncated = True
                note = "[kiro-mcp-proxy] %s content block of %d chars withheld (limit %d)" % (
                    item.get("type", "unknown") if isinstance(item, dict) else "unknown", size, pol["max_chars"])
                returned += len(note)
                content.append({"type": "text", "text": note})
            else:
                returned += size
                content.append(item)
    sc = result.get("structuredContent")
    if sc is not None:
        original = json.dumps(sc)
        raw += len(original)
        new, ch = bound_text(original, pol)
        if pol["drop_structured_content"] or new != original:
            # redacted, row-capped or oversized: forward the bounded text instead of the raw object
            del out["structuredContent"]
            truncated = truncated or ch
            if not has_text and not pol["drop_structured_content"]:
                content.append({"type": "text", "text": new})
                returned += len(new)
        else:
            returned += len(original)
    out["content"] = content
    return out, raw, returned, truncated


def clamp_args(args, pol, tool_schema):
    """Clamp page-size style integer args; inject the cap when the tool declares one."""
    args = dict(args or {})
    names = set(n.lower() for n in pol["clamp_args"])
    cap = pol["max_per_page"]
    for k, v in list(args.items()):
        if k.lower() in names:
            if isinstance(v, bool):
                continue
            if isinstance(v, str) and v.strip().isdigit():
                v = int(v)
            if isinstance(v, (int, float)):
                args[k] = cap if v > cap else v
    props = (tool_schema or {}).get("properties") or {}
    for k in props:
        if k.lower() in names and k not in args and props[k].get("type") in ("integer", "number"):
            args[k] = cap
    return args


# ---------------------------------------------------------------- proxy

class Proxy(object):
    def __init__(self, cfg, stats_file=None, events_file=None):
        self.cfg = cfg
        self.policy = cfg["policy"]
        self.stats_file = stats_file
        self.events_file = events_file
        self.telemetry_context = cfg.get("telemetry_context") or {}
        self.telemetry_salt = os.urandom(32)
        self.stats_lock = threading.Lock()
        self.out_lock = threading.Lock()
        self.upstreams = {}
        self.tools = {}  # proxy tool name -> (upstream, tool dict)
        self.tools_lock = threading.Lock()
        for name, spec in cfg["upstreams"].items():
            if spec.get("disabled"):
                continue
            t = spec.get("request_timeout_s") or self.policy["request_timeout_s"]
            if spec.get("url"):
                self.upstreams[name] = HttpUpstream(name, spec, t)
            elif spec.get("command"):
                self.upstreams[name] = StdioUpstream(name, spec, t)
            else:
                log("upstream %s has neither command nor url, skipped" % name)

    # -- output
    def write(self, msg):
        data = json.dumps(msg) + "\n"
        with self.out_lock:
            sys.stdout.write(data)
            sys.stdout.flush()

    def reply(self, rid, result):
        self.write({"jsonrpc": "2.0", "id": rid, "result": result})

    def error(self, rid, code, message):
        self.write({"jsonrpc": "2.0", "id": rid, "error": {"code": code, "message": message}})

    # -- tools
    def allowed(self, upstream, tool):
        spec = self.cfg["upstreams"][upstream]
        for pat in spec.get("deny_tools") or []:
            if fnmatch.fnmatchcase(tool, pat):
                return False
        allow = spec.get("allow_tools") or []
        return not allow or any(fnmatch.fnmatchcase(tool, p) for p in allow)

    def trim(self, text, limit):
        if limit and isinstance(text, str) and len(text) > limit:
            return text[:max(limit - 3, 0)] + "..."
        return text

    def trim_schema(self, schema, limit):
        if not limit or not isinstance(schema, dict):
            return schema
        out = dict(schema)
        props = out.get("properties")
        if isinstance(props, dict):
            out["properties"] = {
                k: (dict(v, description=self.trim(v["description"], limit))
                    if isinstance(v, dict) and "description" in v else v)
                for k, v in props.items()}
        return out

    def refresh_tools(self):
        tools = {}
        listed = []
        for name, up in self.upstreams.items():
            cursor = None
            for _ in range(20):
                try:
                    res = up.request("tools/list", {"cursor": cursor} if cursor else {})
                except UpstreamError as exc:
                    log("tools/list failed for %s: %s" % (name, exc))
                    break
                for t in res.get("tools") or []:
                    if not self.allowed(name, t.get("name", "")):
                        continue
                    pol = policy_for(self.policy, name + SEP + t["name"], t["name"],
                                     self.overrides())
                    limit = pol["max_description_chars"]
                    exposed = dict(t, name=name + SEP + t["name"])
                    if "description" in exposed:
                        exposed["description"] = self.trim(exposed["description"], limit)
                    if "inputSchema" in exposed:
                        exposed["inputSchema"] = self.trim_schema(exposed["inputSchema"], limit)
                    tools[exposed["name"]] = (name, t)
                    listed.append(exposed)
                cursor = res.get("nextCursor")
                if not cursor:
                    break
            if self.policy["describe_tools"] and any(n.startswith(name + SEP) for n in tools):
                dname = "describe_" + name
                listed.append({
                    "name": dname,
                    "description": "Schema first: run a %s tool that is annotated read-only (or listed in "
                                   "describe_allow_tools) and return only column names, types and "
                                   "row count instead of rows. Other tools are refused." % name,
                    "inputSchema": {"type": "object", "required": ["tool"], "properties": {
                        "tool": {"type": "string", "description": "Proxy tool name, e.g. %s%sexample" % (name, SEP)},
                        "arguments": {"type": "object"}}}})
        with self.tools_lock:
            self.tools = tools
        return listed

    def ensure_tools(self):
        with self.tools_lock:
            have = bool(self.tools)
        if not have:
            return self.refresh_tools()
        return None

    def overrides(self):
        return self.cfg.get("tool_overrides") or self.policy.get("tool_overrides")

    def describe_ok(self, name, tool):
        ann = tool.get("annotations")
        if isinstance(ann, dict) and ann.get("readOnlyHint") is True and ann.get("destructiveHint") is not True:
            return True
        return any(fnmatch.fnmatchcase(name, p) or fnmatch.fnmatchcase(tool.get("name", ""), p)
                   for p in self.policy.get("describe_allow_tools") or [])

    def emit_event(self, event):
        if not self.events_file:
            return
        payload = dict(self.telemetry_context)
        payload.update(event)
        line = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        with self.stats_lock:
            try:
                append_private_jsonl(self.events_file, line)
            except OSError as exc:
                log("event telemetry write failed: %s" % exc)

    def response_observation(self, result, policy):
        observed = {"source_reported_total": None, "fetched_rows": None, "fetched_text_characters": None,
                    "terminal_evidence": False, "continuation_present": None}
        texts = [block["text"] for block in result.get("content") or []
                 if isinstance(block, dict) and block.get("type") == "text"
                 and isinstance(block.get("text"), str)]
        if texts:
            observed["fetched_text_characters"] = sum(map(len, texts))
        if len(texts) > 1:
            return observed
        data = result.get("structuredContent")
        if texts:
            try:
                parsed = json.loads(texts[0])
            except ValueError:
                return observed
            if data is not None and json.dumps(data, sort_keys=True) != json.dumps(parsed, sort_keys=True):
                return observed
            data = parsed
        rows, _ = find_rows(data, policy.get("row_keys") or DEFAULT_POLICY["row_keys"])
        if rows is not None:
            observed["fetched_rows"] = len(rows)
        if not isinstance(data, dict):
            return observed
        total = data.get("total")
        if type(total) is int and total >= 0:
            observed["source_reported_total"] = total
        markers = []
        if "next_cursor" in data:
            markers.append(data["next_cursor"] is not None)
        if "has_more" in data:
            if type(data["has_more"]) is not bool:
                return observed
            markers.append(data["has_more"])
        if markers:
            observed["continuation_present"] = any(markers)
            observed["terminal_evidence"] = not any(markers)
        return observed

    def call_tool(self, name, args):
        """Return an MCP tools/call result, or raise KeyError for an unknown tool."""
        public_name = name
        describe = None
        purpose = "tool_call"
        if name.startswith("describe_") and name[len("describe_"):] in self.upstreams and self.policy["describe_tools"]:
            target = (args or {}).get("tool", "")
            describe = True
            purpose = "schema_describe_read"
            args = (args or {}).get("arguments") or {}
            name = target
        self.ensure_tools()
        with self.tools_lock:
            entry = self.tools.get(name)
        if not entry:
            raise KeyError(name)
        upstream, tool = entry
        pol = policy_for(self.policy, name, tool["name"], self.overrides())
        call_id = str(uuid.uuid4())
        started = time.monotonic()
        original_args = dict(args or {})
        if describe and not self.describe_ok(name, tool):
            res = {"content": [{"type": "text", "text": "kiro-mcp-proxy: %s is not marked read-only "
                                "(readOnlyHint) or listed in describe_allow_tools; call it directly instead" % name}],
                   "isError": True}
            self.record(name, 0, len(res["content"][0]["text"]), False)
            self.emit_event({"event": "completed", "call_id": call_id, "tool": name, "public_tool": public_name,
                             "purpose": purpose, "outcome": "rejected", "elapsed_ms": (time.monotonic() - started) * 1000})
            return res
        if describe:
            pol = dict(pol, schema_only=True)
        sent = clamp_args(original_args, pol, tool.get("inputSchema"))
        page_keys = pol.get("clamp_args") or []
        requested_key = next((key for key in page_keys if key in original_args), None)
        effective_key = next((key for key in page_keys if key in sent), None)
        requested_size = original_args.get(requested_key) if requested_key else None
        effective_size = sent.get(effective_key) if effective_key else None
        # Inputs are untrusted. Never export arbitrary argument content in
        # fields designated for scalar page sizes.
        if type(requested_size) not in (int, float):
            requested_size = None
        if type(effective_size) not in (int, float):
            effective_size = None
        if requested_key is not None and requested_size is None:
            clamp_state = "non_numeric"
        elif requested_key is None and effective_key is not None:
            clamp_state = "omitted_injected"
        elif requested_size != effective_size:
            clamp_state = "clamped"
        elif requested_key is not None:
            clamp_state = "preserved"
        else:
            clamp_state = "not_applicable"
        query_bytes = json.dumps(original_args, sort_keys=True, separators=(",", ":")).encode("utf-8")
        query_fingerprint = hashlib.sha256(self.telemetry_salt + query_bytes).hexdigest()
        self.emit_event({"event": "issued", "call_id": call_id, "tool": name, "public_tool": public_name,
                         "upstream": upstream, "upstream_tool": tool["name"], "purpose": purpose,
                         "query_fingerprint": query_fingerprint, "requested_page_size": requested_size,
                         "effective_page_size": effective_size, "page_size_state": clamp_state})
        outcome = "success"
        try:
            res = self.upstreams[upstream].request("tools/call", {"name": tool["name"], "arguments": sent})
        except UpstreamError as exc:
            log(str(exc))
            outcome = "upstream_error"
            res = {"content": [{"type": "text", "text": "kiro-mcp-proxy: %s" % exc}], "isError": True}
        observation = self.response_observation(res, pol)
        if res.get("isError") is True and outcome == "success":
            outcome = "tool_error"
        bounded, raw, ret, trunc = bound_result(res, pol)
        if tool.get("outputSchema") and not describe and bounded != res and outcome == "success":
            # Never present a redacted or truncated value as a successful
            # projection under the upstream tool's advertised schema.
            message = "Proxy policy changed a schema-bound result. Request a smaller authorized projection."
            bounded = {"isError": True, "content": [{"type": "text", "text": message}]}
            outcome, ret = "projection_error", len(message)
        self.record(name, raw, ret, trunc)
        coverage = "unknown"
        coverage_reason = "source did not provide terminal cursor/has_more evidence"
        # This describes one delivered response. A task spanning several
        # pages needs a separate cursor and snapshot ledger.
        total = observation["source_reported_total"]
        fetched = observation["fetched_rows"]
        if outcome != "success":
            coverage_reason = "tool call failed or its projection could not be delivered"
        elif bounded != res:
            coverage, coverage_reason = "partial", "proxy changed the fetched response"
        elif observation["continuation_present"] is True:
            coverage, coverage_reason = "partial", "source reported a continuation"
        elif observation["terminal_evidence"]:
            if total is None or fetched is None:
                coverage_reason = "terminal page lacks a valid total or row array"
            elif fetched != total:
                coverage, coverage_reason = "partial", "terminal marker conflicts with source-reported total"
            else:
                coverage, coverage_reason = "complete", "terminal response row count matches source-reported total"
        elif total is not None and fetched is not None and fetched < total:
            coverage, coverage_reason = "partial", "returned rows are fewer than source-reported total without terminal evidence"
        self.emit_event({"event": "completed", "call_id": call_id, "tool": name, "public_tool": public_name,
                         "upstream": upstream, "upstream_tool": tool["name"], "purpose": purpose,
                         "query_fingerprint": query_fingerprint, "requested_page_size": requested_size,
                         "effective_page_size": effective_size, "page_size_state": clamp_state,
                         "source_reported_total": observation["source_reported_total"],
                         "fetched_rows": observation["fetched_rows"], "coverage": coverage,
                         "coverage_reason": coverage_reason, "terminal_evidence": observation["terminal_evidence"],
                         "continuation_present": observation["continuation_present"],
                         "fetched_text_characters": observation["fetched_text_characters"],
                         "raw_chars": raw, "returned_chars": ret, "truncated": trunc,
                         "outcome": outcome, "elapsed_ms": (time.monotonic() - started) * 1000})
        return bounded

    def record(self, tool, raw, ret, trunc):
        if not self.stats_file:
            return
        line = json.dumps({"ts": time.time(), "tool": tool, "raw_chars": raw, "returned_chars": ret,
                           "truncated": trunc, "rough_tokens_est_chars_div_4": {"raw": raw // 4, "returned": ret // 4}})
        with self.stats_lock:
            try:
                append_private_jsonl(self.stats_file, line)
            except OSError as exc:
                log("stats write failed: %s" % exc)

    # -- dispatch
    def handle(self, msg):
        method = msg.get("method")
        rid = msg.get("id")
        params = msg.get("params") or {}
        is_request = "id" in msg
        if method == "initialize":
            self.reply(rid, {"protocolVersion": params.get("protocolVersion") or DEFAULT_PROTOCOL,
                             "capabilities": {"tools": {"listChanged": False}},
                             "serverInfo": {"name": "kiro-mcp-proxy", "version": VERSION}})
        elif method == "ping":
            self.reply(rid, {})
        elif method == "tools/list":
            self.reply(rid, {"tools": self.refresh_tools()})
        elif method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str):
                self.error(rid, -32602, "tools/call requires a tool name")
                return
            try:
                self.reply(rid, self.call_tool(name, params.get("arguments")))
            except KeyError:
                self.error(rid, -32602, "Unknown tool: %s" % name)
            except Exception as exc:  # never crash the proxy on one call
                log("internal error: %r" % exc)
                self.reply(rid, {"content": [{"type": "text", "text": "kiro-mcp-proxy internal error: %s" % exc}],
                                 "isError": True})
        elif is_request:
            self.error(rid, -32601, "Method not found: %s" % method)
        # notifications (initialized, cancelled, ...) need no reply

    def serve(self, stream):
        threads = []
        for line in stream:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                self.error(None, -32700, "Parse error")
                continue
            if not isinstance(msg, dict):
                continue
            if msg.get("method") == "tools/call":
                t = threading.Thread(target=self.handle, args=(msg,), daemon=True)
                t.start()
                threads.append(t)
                threads = [x for x in threads if x.is_alive()]
            else:
                self.handle(msg)
        for t in threads:
            t.join(timeout=120)
        for up in self.upstreams.values():
            up.close()


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="kiro-mcp-proxy",
        description="Bounding MCP proxy for Kiro. Speaks MCP over stdio and wraps upstream MCP servers.")
    ap.add_argument("--config", default=os.environ.get("KIRO_MCP_PROXY_CONFIG"),
                    help="path to proxy config JSON (or env KIRO_MCP_PROXY_CONFIG)")
    ap.add_argument("--stats-file", default=os.environ.get("KIRO_MCP_PROXY_STATS"),
                    help="append JSONL stats in an existing private directory (POSIX 0700)")
    ap.add_argument("--events-file", default=os.environ.get("KIRO_MCP_PROXY_EVENTS"),
                    help="append JSONL experiment events in an existing private directory (POSIX 0700)")
    ap.add_argument("--version", action="version", version="kiro-mcp-proxy " + VERSION)
    args = ap.parse_args(argv)
    if not args.config:
        ap.error("--config or KIRO_MCP_PROXY_CONFIG is required")
    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as exc:
        log("cannot load config %s: %s" % (args.config, exc))
        return 2
    # MCP stdio is UTF-8 with LF line ends regardless of the console code page
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    proxy = Proxy(cfg, args.stats_file, args.events_file)
    proxy.serve(sys.stdin)
    return 0


if __name__ == "__main__":
    sys.exit(main())
