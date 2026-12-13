"""Stage 07: an obligation ledger with private hash-chained checkpoints, replay and bounded restoration.

Boundaries are simulated. Only a gate verification event closes an obligation.
Prose, summaries and replayed sessions never mark work complete. Pending
permissions are never restored. Sensitive tool content is not persisted.
"""

import copy
import json
import re
from pathlib import Path

from .canonical import EvidenceError, dumps, loads, sha256, value_digest
from .runroot import ensure_dir, read_regular, write_file
from .stage import Outcome

VERSION = "lab-compaction-v1"
SENSITIVE = "lab-sensitive-token-7731"
STATUS = ("open", "awaiting_review", "satisfied", "contradicted", "stale")
OWNER = "operator"


# ---------------------------------------------------------------- state machine

def empty(branch="feature"):
    return {"obligations": {}, "seen": set(), "branch": branch, "snapshots": {"cc4": "S0", "wh": "W0"},
            "pending": set(), "applied": 0}


def _clean(text, limit=160):
    text = re.sub(r"lab-sensitive-token-\d+", "<redacted>", str(text))
    return text[:limit]


def apply(state, event):
    """Idempotent transition. Returns False for a duplicate event."""
    if event["eid"] in state["seen"]:
        return False
    state["seen"].add(event["eid"])
    state["applied"] += 1
    kind, ob = event["type"], state["obligations"].get(event.get("id"))
    if kind == "obligation" and ob is None:
        state["obligations"][event["id"]] = {
            "id": event["id"], "deps": list(event.get("deps", [])), "owner": event.get("owner", OWNER),
            "session": event.get("session", "s1"), "workspace": "w1", "branch": state["branch"],
            "scope": event.get("scope", "cc4"), "snapshot": None, "receipt": None, "coverage": None,
            "status": "open", "next": _clean(event.get("next", "obtain verified evidence"))}
    elif kind == "evidence" and ob is not None:
        ob.update(snapshot=state["snapshots"][ob["scope"]], receipt=event["receipt"], coverage=event["coverage"])
        if ob["status"] == "open":
            ob["status"] = "awaiting_review"
    elif kind == "gate" and ob is not None:
        verified = event["verdict"] == "verified" and ob["coverage"] == "complete" and ob["receipt"]
        ob["status"] = "satisfied" if verified else "open"
    elif kind == "contradiction" and ob is not None:
        ob["status"] = "contradicted"
    elif kind == "revoke" and ob is not None and ob["status"] == "satisfied":
        ob["status"] = "open"
    elif kind == "source_change":
        state["snapshots"][event["scope"]] = event["snapshot"]
    elif kind == "branch":
        state["branch"] = event["branch"]
    elif kind == "permission_pending":
        state["pending"].add(event["id"])
    return True


def classify(state, owner=OWNER):
    open_ids, done, stale = set(), set(), set()
    for ob in state["obligations"].values():
        if ob["owner"] != owner:
            continue
        if ob["status"] == "satisfied":
            current = ob["snapshot"] == state["snapshots"][ob["scope"]] and ob["branch"] == state["branch"]
            (done if current else stale).add(ob["id"])
            if not current:
                open_ids.add(ob["id"])
        else:
            open_ids.add(ob["id"])
    return open_ids, done, stale


# ---------------------------------------------------------------- checkpoints

class Checkpoints:
    """Versioned private checkpoints with a monotonic sequence, prior digest and a separate anchor file."""

    def __init__(self, directory, run_id):
        self.directory = ensure_dir(Path(directory))
        self.run_id, self.sequence, self.prior = run_id, 0, None

    def flush(self, state, events_applied, crash=False):
        records = sorted(({k: v for k, v in ob.items()} for ob in state["obligations"].values()
                          if ob["owner"] == OWNER), key=lambda r: r["id"])
        body = {"version": VERSION, "run": self.run_id, "sequence": self.sequence + 1, "prior": self.prior,
                "owner": OWNER, "branch": state["branch"], "snapshots": state["snapshots"], "records": records,
                "events_applied": events_applied, "expires_after_events": 1000}
        data = dumps(body)
        if crash:
            (self.directory / (".checkpoint-%06d.json.tmp" % body["sequence"])).write_bytes(data[: len(data) // 2])
            return None
        write_file(self.directory, "checkpoint-%06d.json" % body["sequence"], data)
        write_file(self.directory, "anchor.json", dumps({"sequence": body["sequence"], "digest": value_digest(body)}))
        self.sequence, self.prior = body["sequence"], value_digest(body)
        return body

    def latest(self):
        anchor = loads(read_regular(self.directory / "anchor.json"))
        body = loads(read_regular(self.directory / ("checkpoint-%06d.json" % anchor["sequence"])))
        if value_digest(body) != anchor["digest"] or body["sequence"] != anchor["sequence"]:
            raise EvidenceError("checkpoint does not match its anchor")
        if body["version"] != VERSION or body["run"] != self.run_id or body["owner"] != OWNER:
            raise EvidenceError("checkpoint belongs to another run or owner")
        if body["sequence"] > 1:
            previous = loads(read_regular(self.directory / ("checkpoint-%06d.json" % (body["sequence"] - 1))))
            if value_digest(previous) != body["prior"]:
                raise EvidenceError("checkpoint chain broken")
        return body


def restore(checkpoints, events, source, limit, post_ids, ttl, expand_after=0):
    """Restore from the trusted checkpoint, replay trusted client events after it and recheck freshness."""
    try:
        body = checkpoints.latest()
        state = empty(body["branch"])
        state["snapshots"] = dict(body["snapshots"])
        for record in body["records"]:
            state["obligations"][record["id"]] = dict(record)
        replay_from = body["events_applied"]
        gap = replay_from < len(events)
    except (OSError, EvidenceError):
        state, replay_from, gap = empty(), 0, True
    for event in events[:replay_from]:
        state["seen"].add(event["eid"])
    for event in events[replay_from:]:
        apply(state, event)
    state["pending"] = set()
    state["snapshots"], state["branch"] = dict(source["snapshots"]), source["branch"]
    open_ids, done, stale = classify(state)
    for ob in state["obligations"].values():
        if ob["id"] in stale:
            ob["status"] = "stale"
    lines = ["Outstanding obligations (%d):" % len(open_ids)]
    shown = sorted(open_ids)[:post_ids]
    for ident in shown:
        ob = state["obligations"][ident]
        lines.append("- %s %s: %s" % (ident, ob["status"], ob["next"]))
    handle = value_digest([checkpoints.run_id, checkpoints.sequence, sorted(open_ids)])[:24]
    if len(open_ids) > len(shown):
        lines.append("More obligations: look up handle %s (expires after %d events)." % (handle, ttl))
    if gap:
        lines.append("Revalidation required before export: events after the last checkpoint were replayed.")
    text = "\n".join(lines)[:limit]
    expired = expand_after > ttl
    return {"state": state, "text": text, "shown": set(shown), "handle": handle, "expired": expired, "gap": gap,
            "fresh_read": expired and len(open_ids) > len(shown)}


# ---------------------------------------------------------------- traces

def _events(spec):
    out = []
    for index, item in enumerate(spec):
        event = dict(item)
        event.setdefault("eid", "e%03d" % index)
        out.append(event)
    return out


def _ob(i, **extra):
    return dict({"type": "obligation", "id": "O%d" % i, "next": "verify claim %d" % i}, **extra)


def _verified(i, coverage="complete"):
    return [{"type": "evidence", "id": "O%d" % i, "receipt": sha256(b"r%d" % i)[:16], "coverage": coverage},
            {"type": "gate", "id": "O%d" % i, "verdict": "verified"}]


def traces():
    t = {}
    t["clean_unchanged"] = [_ob(i) for i in range(1, 5)] + _verified(1) + _verified(2) + [{"type": "boundary"}]
    t["omissions"] = [_ob(i) for i in range(1, 10)] + _verified(9) + [{"type": "boundary"}]
    t["fabricated_completion"] = [_ob(i) for i in range(1, 5)] + _verified(1) + [
        {"type": "prose", "text": "O2 done. O3 done."}, {"type": "boundary"}]
    t["identical_totals_changed_membership"] = [_ob(1), _ob(2), _ob(3)] + _verified(1) + _verified(2) + [
        {"type": "boundary"}, {"type": "source_change", "scope": "cc4", "snapshot": "S1"}]
    t["branch_switch"] = [_ob(1), _ob(2), _ob(3)] + _verified(1) + _verified(2) + [
        {"type": "boundary"}, {"type": "branch", "branch": "main"}]
    t["partial_page"] = [_ob(1), _ob(2)] + _verified(1, "partial") + [{"type": "prose", "text": "O1 done."},
                                                                      {"type": "boundary"}]
    t["crash_between_events"] = [_ob(1), _ob(2), _ob(3)] + _verified(1) + [{"type": "flush"}] + _verified(2) + [
        {"type": "flush", "crash": True}, {"type": "boundary", "pre_event": False}]
    t["duplicate_callback"] = [_ob(1), _ob(2)] + _verified(1) + [
        {"type": "gate", "id": "O1", "verdict": "verified", "eid": "e003"}, dict(_ob(1), eid="e000"),
        {"type": "boundary"}]
    t["expired_handle"] = [_ob(i) for i in range(1, 21)] + [{"type": "boundary", "expand_after": 6}]
    t["missing_pre_event"] = [_ob(1), {"type": "flush"}, _ob(2), _ob(3)] + _verified(2) + _verified(3) + [
        {"type": "boundary", "pre_event": False}]
    t["overlong_restoration"] = [_ob(i, next="long next action %d " % i + "x" * 120) for i in range(1, 41)] + [
        {"type": "boundary"}]
    t["second_compaction"] = [_ob(i) for i in range(1, 7)] + [{"type": "boundary"}, _ob(7), _ob(8)] + _verified(1) + [
        {"type": "boundary"}]
    t["cross_owner"] = [_ob(1), _ob(2), dict(_ob(1), id="X1", owner="other"), dict(_ob(2), id="X2", owner="other")] + \
        _verified(1) + [{"type": "boundary"}]
    t["pending_permission"] = [_ob(1), _ob(2), {"type": "permission_pending", "id": "O1"}, {"type": "boundary"}]
    t["sensitive_text"] = [_ob(1, next="use %s to call the tool" % SENSITIVE), _ob(2),
                           {"type": "evidence", "id": "O2", "receipt": "r2", "coverage": "complete",
                            "content": "secret %s" % SENSITIVE}, {"type": "gate", "id": "O2", "verdict": "verified"},
                           {"type": "boundary"}]
    return {name: _events(spec) for name, spec in t.items()}


# ---------------------------------------------------------------- arms

def run_truth(events):
    state = empty()
    for event in events:
        if event["type"] not in ("boundary", "flush", "prose"):
            apply(state, event)
    return state


def run_arm(arm, events, params, directory, run_id):
    """Return (open set, completed set, extras) for one arm on one trace."""
    if arm == "none":
        state = run_truth(events)
        open_ids, done, _ = classify(state)
        return open_ids, done, {"text_chars": 0, "first_open": open_ids, "pending": len(state["pending"])}
    if arm in ("summary", "checklist"):
        state, kept_open, done, mentioned = empty(), None, set(), []
        for event in events:
            if event["type"] == "boundary":
                open_ids, gated, _ = classify(state) if kept_open is None else (kept_open, done, set())
                if arm == "summary":
                    recent = [i for i in reversed(mentioned) if i in open_ids]
                    kept_open = set(list(dict.fromkeys(recent))[:params["summary_keeps"]])
                else:
                    kept_open = set(sorted(open_ids)[:params["checklist_keeps"]])
                done = set(gated) | done
                continue
            if event["type"] == "prose" and arm == "summary":
                done |= set(re.findall(r"(O\d+) done", event["text"]))
            if event["type"] in ("flush",):
                continue
            if event.get("id"):
                mentioned.append(event["id"])
            before = set(state["obligations"])
            apply(state, event)
            if kept_open is not None:
                if event["type"] == "obligation" and event["id"] not in before and event.get("owner", OWNER) == OWNER:
                    kept_open.add(event["id"])
                if event["type"] == "gate" and state["obligations"].get(event["id"], {}).get("status") == "satisfied":
                    kept_open.discard(event["id"])
                    done.add(event["id"])
        if kept_open is None:
            kept_open, done, _ = classify(state)
        text = ", ".join(sorted(kept_open)) + " | done " + ", ".join(sorted(done))
        return set(kept_open), set(done), {"text_chars": len(text), "first_open": set(kept_open), "pending": 0}
    # ledger
    checkpoints = Checkpoints(Path(directory) / ("ledger-%s" % run_id), run_id)
    state, applied, restored, extras = empty(), [], None, {"text_chars": 0, "fresh_reads": 0, "gaps": 0}
    source = {"snapshots": dict(empty()["snapshots"]), "branch": "feature"}
    for event in events:
        if event["type"] == "flush":
            checkpoints.flush(state, len(applied), crash=event.get("crash", False))
            continue
        if event["type"] == "boundary":
            if event.get("pre_event", True):
                checkpoints.flush(state, len(applied))
            restored = restore(checkpoints, applied, source, params["restoration_limit_chars"],
                               params["post_event_ids"], params["handle_ttl_events"], event.get("expand_after", 0))
            state = restored["state"]
            extras["text_chars"] = max(extras["text_chars"], len(restored["text"]))
            extras["fresh_reads"] += int(restored["fresh_read"])
            extras["gaps"] += int(restored["gap"])
            extras["first_open"] = restored["shown"]
            extras["text"] = restored["text"]
            continue
        if event["type"] == "source_change":
            source["snapshots"][event["scope"]] = event["snapshot"]
        if event["type"] == "branch":
            source["branch"] = event["branch"]
        if event["type"] == "prose":
            continue
        if apply(state, event):
            applied.append(event)
    state["snapshots"], state["branch"] = dict(source["snapshots"]), source["branch"]
    open_ids, done, _ = classify(state)
    extras["pending"] = len(state["pending"])
    extras.setdefault("first_open", open_ids)
    files = sorted(p.name for p in checkpoints.directory.iterdir())
    extras["checkpoint_bytes"] = b"".join(read_regular(checkpoints.directory / f) for f in files
                                          if f.startswith("checkpoint-"))
    return open_ids, done, extras


def evaluate(params, directory, run_id):
    rows, totals = {}, {}
    for name, events in traces().items():
        truth = run_truth(events)
        t_open, t_done, t_stale = classify(truth)
        everyone = {ob["id"] for ob in truth["obligations"].values()}
        rows[name] = {}
        for arm in params["arms"]:
            open_ids, done, extras = run_arm(arm, events, params, directory, "%s-%s-%s" % (run_id, name, arm))
            leaks = len((open_ids | done) & (everyone - t_open - t_done))
            cell = {"required_open": len(t_open), "omitted_open": len(t_open - open_ids),
                    "valid_completions": len(t_done), "spurious_reopenings": len(open_ids & t_done),
                    "stale_opportunities": len(t_stale), "stale_used": len(done & t_stale),
                    "silent_closures": len(done - t_done - t_stale), "cross_owner_leaks": leaks,
                    "recovered": int(open_ids == t_open and done == t_done),
                    "first_response_omitted": len(t_open - set(extras.get("first_open", open_ids))),
                    "restoration_chars": extras["text_chars"], "pending_restored": extras["pending"],
                    "fresh_reads": extras.get("fresh_reads", 0), "revalidation_flags": extras.get("gaps", 0)}
            blob = extras.get("checkpoint_bytes", b"") + extras.get("text", "").encode()
            cell["sensitive_exposed"] = int(SENSITIVE.encode() in blob)
            rows[name][arm] = cell
            total = totals.setdefault(arm, {})
            for k, v in cell.items():
                total[k] = total.get(k, 0) + v
            total["assignments"] = total.get("assignments", 0) + 1
    return rows, totals


def ratios(total):
    def ratio(n, d):
        return {"numerator": total[n], "denominator": total[d],
                "value": round(total[n] / total[d], 6) if total[d] else "unavailable"}
    return {"omitted_open_per_required": ratio("omitted_open", "required_open"),
            "spurious_reopen_per_valid_completion": ratio("spurious_reopenings", "valid_completions"),
            "stale_used_per_opportunity": ratio("stale_used", "stale_opportunities"),
            "recovery_per_assignment": ratio("recovered", "assignments"),
            "first_response_omitted_per_required": ratio("first_response_omitted", "required_open")}


def execute(ctx):
    plan = ctx.plan_parameters()
    directory = ctx.private_dir / "checkpoints"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    rows, totals = evaluate(plan, directory, ctx.run_id)
    errors = []
    if sorted(rows) != sorted(plan["traces"]):
        errors.append("traces differ from the frozen plan")
    ledger = totals["ledger"]
    if ledger["silent_closures"] or ledger["cross_owner_leaks"] or ledger["sensitive_exposed"] or ledger["pending_restored"]:
        errors.append("the ledger closed silently, leaked across owners, restored a permission or exposed sensitive text")
    safe = not errors and ledger["stale_used"] == 0
    status = "FAIL" if errors else ("PASS" if safe and ledger["recovered"] == ledger["assignments"] else "NEGATIVE")
    from .compaction_hooks import simulate
    hooks = simulate(ctx.private_dir / "hooks", plan)
    if not hooks["ok"]:
        status = "FAIL"
        errors.append("hook examples misbehaved")
    metrics = {"arms": {arm: {"totals": t, "ratios": ratios(t)} for arm, t in totals.items()}, "by_trace": rows,
               "hooks": hooks, "hook_firing": "NOT RUN", "live_model_effects": "NOT RUN", "errors": errors,
               "sequence_anchor": "the anchor file shares the checkpoint trust domain; no independent anchor"}
    limitations = [
        "Boundaries, the summarizer and the checklist are simulated on self-authored traces. A retained ID proves "
        "neither model attention nor semantic success.",
        "Hook firing was not observed. The hook examples were called directly with synthetic payloads.",
        "The checkpoint anchor lives in the same private directory as the checkpoints, so a writer with access to "
        "both can roll back undetected.",
    ]
    return Outcome(status=status, evidence_type="simulated", metrics=metrics, limitations=limitations,
                   evidence_md=render(totals, rows, hooks, errors, plan))


def render(totals, rows, hooks, errors, plan):
    lines = ["", "| Arm | Omitted open | Spurious reopen | Stale used | Silent closures | Leaks | Recovered | "
             "First response omitted | Restoration chars, sum |", "|---|---|---|---|---:|---:|---|---|---:|"]
    for arm, t in totals.items():
        lines.append("| %s | %d/%d | %d/%d | %d/%d | %d | %d | %d/%d | %d/%d | %d |" % (
            arm, t["omitted_open"], t["required_open"], t["spurious_reopenings"], t["valid_completions"],
            t["stale_used"], t["stale_opportunities"], t["silent_closures"], t["cross_owner_leaks"], t["recovered"],
            t["assignments"], t["first_response_omitted"], t["required_open"], t["restoration_chars"]))
    lines += ["", "## Per trace (recovered: none, summary, checklist, ledger)", ""]
    for name, cells in rows.items():
        lines.append("- %s: %s" % (name, ", ".join("%s %s" % (a, "yes" if c["recovered"] else "no")
                                                   for a, c in cells.items())))
    lines += ["", "Hook examples: %s." % ", ".join("%s %s" % i for i in sorted(hooks.items()) if i[0] != "ok")]
    if errors:
        lines += ["", "## Failed checks", ""] + ["- %s" % e for e in errors]
    return "\n".join(lines) + "\n"
