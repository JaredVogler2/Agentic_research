"""Strict JSON reading, deterministic writing and digests for lab evidence.

The canonical compact form matches benchmark.evidence.views.canonical_json:
sorted keys, no whitespace and UTF-8 text. Readers reject duplicate keys,
non-finite numbers, byte order marks and invalid UTF-8 instead of guessing.
"""

import hashlib
import json
import math
import re


class EvidenceError(ValueError):
    """Evidence that cannot be trusted as written."""


def _reject_constant(name):
    raise EvidenceError("non-finite JSON constant %s" % name)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceError("duplicate JSON key %r" % key)
        result[key] = value
    return result


def _finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise EvidenceError("non-finite JSON number %s" % text)
    return value


def loads(data):
    """Parse one JSON document from bytes or text with strict rules."""
    if isinstance(data, (bytes, bytearray)):
        try:
            text = bytes(data).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise EvidenceError("invalid UTF-8") from exc
    elif isinstance(data, str):
        text = data
    else:
        raise EvidenceError("JSON input must be bytes or text")
    if text.startswith("\ufeff"):
        raise EvidenceError("byte order mark not allowed")
    try:
        return json.loads(
            text, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant, parse_float=_finite_float,
        )
    except EvidenceError:
        raise
    except (ValueError, RecursionError) as exc:
        raise EvidenceError("invalid JSON: %s" % exc) from exc


def loads_jsonl(data):
    """Parse newline-delimited JSON. Blank lines are errors, not separators."""
    if isinstance(data, (bytes, bytearray)):
        try:
            data = bytes(data).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise EvidenceError("invalid UTF-8") from exc
    if data and not data.endswith("\n"):
        raise EvidenceError("JSONL must end with a newline")
    rows = []
    for number, line in enumerate(data.splitlines(), 1):
        if not line.strip():
            raise EvidenceError("blank JSONL line %d" % number)
        try:
            rows.append(loads(line))
        except EvidenceError as exc:
            raise EvidenceError("line %d: %s" % (number, exc)) from exc
    return rows


def _check_keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            if type(key) is not str:
                raise EvidenceError("JSON object keys must be strings")
            _check_keys(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _check_keys(item)
    elif type(value) is float and not math.isfinite(value):
        raise EvidenceError("non-finite number")


def dumps(value, *, pretty=True):
    """Deterministic UTF-8 bytes. Pretty output ends with one newline."""
    _check_keys(value)
    if pretty:
        text = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    else:
        text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return text.encode("utf-8")


def jsonl(rows):
    return b"".join(dumps(row, pretty=False) + b"\n" for row in rows)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def value_digest(value):
    return sha256(dumps(value, pretty=False))


SAFE_RELATIVE = re.compile(r"(?!.*\.\.)(?!/)[A-Za-z0-9_./-]+")
DIGEST = re.compile(r"[0-9a-f]{64}")


def safe_relative(path):
    """True for a normalized relative POSIX path without parent or empty segments."""
    if type(path) is not str or not SAFE_RELATIVE.fullmatch(path):
        return False
    parts = path.split("/")
    return all(part not in ("", ".") for part in parts)


_ABSOLUTE = re.compile(
    r"(?<![A-Za-z0-9_.$~-])(?:/(?:home|root|Users|projects|tmp|var|private|mnt|opt|srv|workspace|etc|usr|Volumes)(?=/|\b)"
    r"|[A-Za-z]:[\\/])"
)


def absolute_paths(value, found=None):
    """Return strings in a JSON value that look like local absolute paths."""
    found = [] if found is None else found
    if isinstance(value, dict):
        for key, item in value.items():
            absolute_paths(key, found)
            absolute_paths(item, found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            absolute_paths(item, found)
    elif isinstance(value, str) and _ABSOLUTE.search(value):
        found.append(value)
    return found
