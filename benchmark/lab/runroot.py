"""Private run roots, anchored atomic writes and trusted records outside bundles.

Layout inside a checkout:

    .kiro-validation/lab/<run-id>/<NN-stage>/      mutable stage bundle
    .kiro-validation/lab-records/<run-id>/         journal and completion records

The trust boundary is the checkout, the current user and exclusive execution.
These checks detect later edits, links and replacement. They do not
authenticate a host or protect against a writer who can also edit records.
"""

import os
import secrets
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .canonical import EvidenceError, jsonl, loads, loads_jsonl, safe_relative, sha256
from .summary import valid_run_id

PRIVATE_MASK = 0o077


def default_repo_root():
    return Path(__file__).resolve().parents[2]


def _check_dir(path, *, private):
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode):
        raise EvidenceError("%s is a symbolic link" % Path(path).name)
    if not stat.S_ISDIR(info.st_mode):
        raise EvidenceError("%s is not a directory" % Path(path).name)
    if info.st_uid != os.getuid():
        raise EvidenceError("%s is not owned by the current user" % Path(path).name)
    mask = PRIVATE_MASK if private else 0o022
    if info.st_mode & mask:
        raise EvidenceError("%s permissions are too open" % Path(path).name)


def ensure_dir(path, *, private=True):
    try:
        os.mkdir(path, 0o700)
    except FileExistsError:
        pass
    _check_dir(path, private=private)
    return Path(path)


@dataclass(frozen=True)
class Run:
    repo_root: Path
    run_root: Path
    run_id: str
    records: Path


def open_run(run_root, repo_root=None):
    """Validate or create a private run root at .kiro-validation/lab/<run-id>."""
    repo_root = Path(os.path.abspath(repo_root or default_repo_root()))
    run_root = Path(os.path.abspath(run_root))
    base = repo_root / ".kiro-validation"
    lab = base / "lab"
    if run_root.parent != lab:
        raise EvidenceError("run root must be .kiro-validation/lab/<run-id> inside this checkout")
    run_id = run_root.name
    if not valid_run_id(run_id):
        raise EvidenceError("run ID must match [a-z0-9][a-z0-9_-]{0,63}")
    _check_dir(repo_root, private=False)
    ensure_dir(base, private=False)
    ensure_dir(lab)
    ensure_dir(run_root)
    probe = "%s/probe" % os.path.relpath(run_root, repo_root)
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", probe], cwd=repo_root,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30,
    )
    if ignored.returncode != 0:
        raise EvidenceError("run root is not ignored by Git")
    ensure_dir(base / "lab-records")
    records = ensure_dir(base / "lab-records" / run_id)
    return Run(repo_root, run_root, run_id, records)


def write_file(directory, name, data, mode=0o600):
    """Atomically replace directory/name, anchored to an opened private directory."""
    if not name or "/" in name or name in (".", ".."):
        raise EvidenceError("unsafe file name")
    if type(data) is not bytes:
        raise EvidenceError("file data must be bytes")
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        dfd = os.open(directory, flags)
    except OSError as exc:
        raise EvidenceError("cannot open destination directory: %s" % exc.__class__.__name__) from exc
    try:
        opened = os.fstat(dfd)
        linked = os.lstat(directory)
        if (opened.st_dev, opened.st_ino) != (linked.st_dev, linked.st_ino) or not stat.S_ISDIR(opened.st_mode):
            raise EvidenceError("destination directory changed while opening")
        if opened.st_uid != os.getuid() or opened.st_mode & PRIVATE_MASK:
            raise EvidenceError("destination directory is not private")
        try:
            existing = os.stat(name, dir_fd=dfd, follow_symlinks=False)
        except FileNotFoundError:
            existing = None
        if existing is not None and (not stat.S_ISREG(existing.st_mode) or existing.st_nlink != 1):
            raise EvidenceError("destination %s is a link or special file" % name)
        temp = ".%s.%s.tmp" % (name, secrets.token_hex(6))
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), mode, dir_fd=dfd)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
        except BaseException:
            try:
                os.unlink(temp, dir_fd=dfd)
            except OSError:
                pass
            raise
        os.fsync(dfd)
    finally:
        os.close(dfd)


def write_tree(root, files):
    """Write {relative path: bytes} below a private root, creating private subdirectories."""
    for relative in sorted(files):
        if not safe_relative(relative):
            raise EvidenceError("unsafe bundle path %r" % relative)
        parent = Path(root)
        parts = relative.split("/")
        for part in parts[:-1]:
            parent = ensure_dir(parent / part)
        write_file(parent, parts[-1], files[relative])


def list_bundle(root):
    """Return {relative path: sha256} for every file. Links and special files are errors."""
    root = Path(root)
    _check_dir(root, private=True)
    digests = {}

    def walk(directory, prefix):
        with os.scandir(directory) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                info = entry.stat(follow_symlinks=False)
                relative = prefix + entry.name
                if stat.S_ISLNK(info.st_mode):
                    raise EvidenceError("bundle contains a link: %s" % relative)
                if stat.S_ISDIR(info.st_mode):
                    _check_dir(entry.path, private=True)
                    walk(entry.path, relative + "/")
                elif stat.S_ISREG(info.st_mode):
                    if info.st_nlink != 1:
                        raise EvidenceError("bundle file has extra hard links: %s" % relative)
                    with open(entry.path, "rb") as handle:
                        digests[relative] = sha256(handle.read())
                else:
                    raise EvidenceError("bundle contains a special file: %s" % relative)

    walk(root, "")
    return digests


def read_regular(path):
    info = os.lstat(path)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise EvidenceError("%s must be a regular file" % Path(path).name)
    with open(path, "rb") as handle:
        return handle.read()


def read_journal(records, stage):
    path = Path(records) / ("%s.journal.jsonl" % stage)
    if not os.path.lexists(path):
        return []
    rows = loads_jsonl(read_regular(path))
    for row in rows:
        if type(row) is not dict or type(row.get("attempt")) is not int or row.get("event") not in (
                "start", "finish", "uncertain"):
            raise EvidenceError("malformed journal row")
    return rows


def append_journal(records, stage, event):
    rows = read_journal(records, stage) + [event]
    write_file(records, "%s.journal.jsonl" % stage, jsonl(rows))


def read_record(records, stage):
    path = Path(records) / ("%s.complete.json" % stage)
    record = loads(read_regular(path))
    if type(record) is not dict:
        raise EvidenceError("malformed completion record")
    return record
