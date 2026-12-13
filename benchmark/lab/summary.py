"""Strict reader and writer for docs/research/kiro-evidence-lab/summary.schema.json.

The checks are explicit standard-library code. They implement the published
schema plus lab rules the schema cannot state: no boolean counts, no null
metric without a missing reason, no reason attached to a measured value, no
local absolute paths, failures never above attempts and a FAIL status always
counted as a failure.
"""

import math
import os
import re
import stat
from pathlib import Path

from .canonical import DIGEST, EvidenceError, absolute_paths, dumps, loads, safe_relative, sha256

SCHEMA_VERSION = 1
STAGES = (
    "00-bootstrap", "01-oracle", "02-synthesis", "03-expansion", "04-freshness", "05-acp", "06-claims",
    "07-compaction", "08-routing", "09-delegation", "10-specs", "11-context", "12-handoff", "13-pilot",
    "14-analysis",
)
EVIDENCE_TYPES = (
    "deterministic offline", "scripted", "simulated", "direct MCP", "proxied MCP", "live Kiro",
    "human-graded", "documented", "estimated", "unverified",
)
STATUSES = ("PASS", "NEGATIVE", "INCONCLUSIVE", "NOT RUN", "FAIL")
LIVE_STATUSES = ("NOT RUN", "COMPLETE", "PARTIAL", "FAILED", "UNCERTAIN")
REQUIRED = (
    "schema_version", "stage", "run_id", "revision", "evidence_type", "status", "inputs", "metrics",
    "attempts", "failures", "live_status", "limitations", "next_command",
)
RUN_ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
REVISION = re.compile(r"[0-9a-f]{40}")
COUNT_NAME = re.compile(
    r"(?:^|_)(?:count|counts|attempts|failures|retries|assigned|unstarted|calls|bytes|correct|incorrect|images|"
    r"denominator|numerator|cases|tasks|errors|refused|accepted|matched|checked|passed|failed|states|n)$"
)


def valid_run_id(value):
    return type(value) is str and RUN_ID.fullmatch(value) is not None


def _metric_errors(value, path, errors):
    if isinstance(value, dict):
        reasons = value.get("missing_reasons", {})
        if "missing_reasons" in value:
            if type(reasons) is not dict:
                errors.append("%s.missing_reasons must be an object" % path)
                reasons = {}
            for key, reason in reasons.items():
                if type(reason) is not str or not reason.strip():
                    errors.append("%s.missing_reasons.%s must be a non-empty string" % (path, key))
                elif key not in value:
                    errors.append("%s.missing_reasons.%s names no metric" % (path, key))
                elif value[key] is not None:
                    errors.append("%s.%s is measured but has a missing reason" % (path, key))
        for key, item in value.items():
            if type(key) is not str:
                errors.append("%s has a non-string key" % path)
                continue
            where = "%s.%s" % (path, key)
            if key == "missing_reasons":
                continue
            if item is None and not (type(reasons) is dict and type(reasons.get(key)) is str and reasons[key].strip()):
                errors.append("%s is null without a missing reason" % where)
            if type(item) is bool and COUNT_NAME.search(key):
                errors.append("%s is a boolean count" % where)
            if key == "subcohorts":
                if type(item) is not dict or not item:
                    errors.append("%s must be a non-empty object of labeled subcohorts" % where)
                else:
                    for label, cohort in item.items():
                        if type(cohort) is not dict or cohort.get("evidence_type") not in EVIDENCE_TYPES:
                            errors.append("%s.%s needs a valid evidence_type" % (where, label))
            _metric_errors(item, where, errors)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _metric_errors(item, "%s[%d]" % (path, index), errors)
    elif type(value) is float and not math.isfinite(value):
        errors.append("%s is not finite" % path)


def validate(summary, *, stage=None, run_id=None):
    """Return a list of human-readable errors. An empty list means valid."""
    if type(summary) is not dict:
        return ["summary must be a JSON object"]
    errors = []
    for key in REQUIRED:
        if key not in summary:
            errors.append("missing required property %s" % key)
    for key in sorted(set(summary) - set(REQUIRED)):
        errors.append("unknown property %s" % key)
    if type(summary.get("schema_version")) is not int or summary.get("schema_version") != SCHEMA_VERSION:
        errors.append("schema_version must be the integer 1")
    if summary.get("stage") not in STAGES:
        errors.append("unknown stage")
    elif stage is not None and summary["stage"] != stage:
        errors.append("stage %s does not match expected %s" % (summary["stage"], stage))
    if not valid_run_id(summary.get("run_id")):
        errors.append("run_id must match [a-z0-9][a-z0-9_-]{0,63} exactly")
    elif run_id is not None and summary["run_id"] != run_id:
        errors.append("run_id does not match the run root")
    if type(summary.get("revision")) is not str or not REVISION.fullmatch(summary["revision"]):
        errors.append("revision must be a full 40 character Git commit ID")
    if summary.get("evidence_type") not in EVIDENCE_TYPES:
        errors.append("unknown evidence_type")
    if summary.get("status") not in STATUSES:
        errors.append("unknown status")
    if summary.get("live_status") not in LIVE_STATUSES:
        errors.append("unknown live_status")
    inputs = summary.get("inputs")
    if type(inputs) is not dict:
        errors.append("inputs must be an object")
    else:
        for path, digest in inputs.items():
            if not safe_relative(path):
                errors.append("unsafe input path %r" % path)
            if type(digest) is not str or not DIGEST.fullmatch(digest):
                errors.append("input %r needs a SHA-256 digest" % path)
    if type(summary.get("metrics")) is not dict:
        errors.append("metrics must be an object")
    else:
        _metric_errors(summary["metrics"], "metrics", errors)
    counts_ok = True
    for key in ("attempts", "failures"):
        if type(summary.get(key)) is not int or summary[key] < 0:
            errors.append("%s must be a nonnegative integer" % key)
            counts_ok = False
    if counts_ok:
        if summary["failures"] > summary["attempts"]:
            errors.append("failures exceed attempts")
        if summary.get("status") == "FAIL" and summary["failures"] < 1:
            errors.append("a FAIL summary must count its failed attempt")
    limitations = summary.get("limitations")
    if type(limitations) is not list or any(type(x) is not str or not x.strip() for x in limitations):
        errors.append("limitations must be a list of non-empty strings")
    if summary.get("next_command") is not None and type(summary.get("next_command")) is not str:
        errors.append("next_command must be a string or null")
    leaked = absolute_paths(summary)
    if leaked:
        errors.append("local absolute path in summary: %d value(s)" % len(leaked))
    return errors


def _regular_file(path):
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise EvidenceError("%s must be a regular file, not a link" % Path(path).name)


def resolve_input(key, repo_root, run_root):
    """Inputs prefixed run/ live in the run root. All others are repository paths."""
    if key.startswith("run/"):
        if run_root is None:
            raise EvidenceError("run input %s needs a run root" % key)
        return Path(run_root) / key[4:]
    return Path(repo_root) / key


def input_errors(summary, repo_root, run_root):
    errors = []
    for key, digest in sorted(summary["inputs"].items()):
        path = resolve_input(key, repo_root, run_root)
        try:
            _regular_file(path)
            if sha256(path.read_bytes()) != digest:
                errors.append("input digest mismatch for %s" % key)
        except (OSError, EvidenceError) as exc:
            errors.append("input %s unreadable: %s" % (key, exc.__class__.__name__))
    return errors


def parse(data, *, stage=None, run_id=None):
    summary = loads(data)
    errors = validate(summary, stage=stage, run_id=run_id)
    if errors:
        raise EvidenceError("; ".join(errors))
    return summary


def read(path, *, stage=None, run_id=None, repo_root=None, run_root=None):
    """Read and validate a summary file. Verify input digests when repo_root is given."""
    _regular_file(path)
    summary = parse(Path(path).read_bytes(), stage=stage, run_id=run_id)
    if repo_root is not None:
        errors = input_errors(summary, repo_root, run_root)
        if errors:
            raise EvidenceError("; ".join(errors))
    return summary


def encode(summary):
    errors = validate(summary)
    if errors:
        raise EvidenceError("; ".join(errors))
    return dumps(summary)
