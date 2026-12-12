#!/usr/bin/env python3
"""Install the Kiro configuration from this repository into ~/.kiro or a workspace.

Standard library only. install.sh and install.ps1 are thin launchers that find
a Python 3 and run this file, so macOS, Linux and Windows share one behavior.

Rules:
  * Idempotent. Files are compared by sha256; identical files are left alone.
  * Never silently overwrite user edits. If a destination file differs from the
    new content AND from the version this installer wrote earlier (recorded in
    the manifest), it is copied to <file>.bak-<timestamp> first.
  * The manifest <kiro dir>/.agentic-research-manifest.json records each
    installed file and its sha256, so --uninstall removes only unmodified files.
  * mcp.json is merged: missing server keys are added (disabled), existing
    servers are never replaced. A backup is made first.
  * .env files and secrets are never read, copied or written.
  * No network access, except `git pull --ff-only` with --update.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, ".kiro")
MANIFEST_NAME = ".agentic-research-manifest.json"

ALL_COMPONENTS = ["steering", "hooks", "agents", "skills", "mcp", "proxy"]
DEFAULT_COMPONENTS = ["steering", "hooks", "agents", "skills", "proxy"]

# Files that describe this repository itself and make no sense elsewhere.
REPO_SPECIFIC = {
    "steering/product.md",
    "steering/structure.md",
    "steering/tech.md",
    "hooks/docs-sync.json",
}

HOOK_CMD_RE = re.compile(r"\bpython3 (\.kiro/hooks/scripts/[A-Za-z0-9_.\-]+)")


class InstallError(Exception):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def write_atomic(path, data):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def detect_python(override=None):
    """Return a launcher string that runs Python 3 on this machine."""
    if override:
        return override
    if os.name == "nt":
        candidates = [["py", "-3"], ["python"], ["python3"]]
    else:
        candidates = [["python3"], ["python"]]
    for cmd in candidates:
        if shutil.which(cmd[0]) is None:
            continue
        try:
            out = subprocess.run(
                cmd + ["-c", "import sys; print(sys.version_info[0])"],
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                universal_newlines=True, timeout=20,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if out.returncode == 0 and out.stdout.strip() == "3":
            return " ".join(cmd)
    return "python3"


def json_escape(text):
    return json.dumps(text)[1:-1]


class Installer:
    def __init__(self, args):
        self.args = args
        self.dry = args.dry_run
        self.scope = args.scope
        if self.scope == "workspace":
            base = os.path.abspath(args.target or os.getcwd())
            self.kiro = os.path.join(base, ".kiro")
        else:
            self.kiro = os.path.join(os.path.expanduser("~"), ".kiro")
        self.manifest_path = os.path.join(self.kiro, MANIFEST_NAME)
        self.manifest = self.load_manifest()
        self.actions = []
        self.timestamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
        self.python = detect_python(args.python)
        self.errors = []

    # ---- manifest -------------------------------------------------------
    def load_manifest(self):
        empty = {"version": 1, "files": {}, "mcp_servers": {}}
        if not os.path.isfile(self.manifest_path):
            return empty
        try:
            data = json.loads(read_bytes(self.manifest_path).decode("utf-8"))
        except ValueError:
            raise InstallError("manifest is not valid JSON: " + self.manifest_path)
        data.setdefault("files", {})
        data.setdefault("mcp_servers", {})
        return data

    def save_manifest(self):
        if self.dry:
            return
        if not self.manifest["files"] and not self.manifest["mcp_servers"]:
            if os.path.isfile(self.manifest_path):
                os.unlink(self.manifest_path)
            return
        text = json.dumps(self.manifest, indent=2, sort_keys=True) + "\n"
        data = text.encode("utf-8")
        if os.path.isfile(self.manifest_path) and read_bytes(self.manifest_path) == data:
            return
        write_atomic(self.manifest_path, data)

    # ---- helpers --------------------------------------------------------
    def note(self, verb, path, detail=""):
        self.actions.append((verb, path, detail))

    def dest(self, rel):
        return os.path.join(self.kiro, *rel.split("/"))

    def backup(self, path):
        name = path + ".bak-" + self.timestamp
        n = 1
        while os.path.exists(name):
            n += 1
            name = "%s.bak-%s-%d" % (path, self.timestamp, n)
        if not self.dry:
            shutil.copy2(path, name)
        self.note("backup", name, "copy of " + path)
        return name

    # ---- component sources ---------------------------------------------
    def collect(self, component):
        """Return a list of (rel path under .kiro, bytes)."""
        items = []
        if component == "steering":
            items += self.tree("steering", ".md")
        elif component == "agents":
            items += self.tree("agents", ".json")
        elif component == "skills":
            items += self.tree("skills", None)
        elif component == "hooks":
            for rel, data in self.tree("hooks", None):
                if rel.endswith(".json"):
                    data = self.render_hook(data)
                items.append((rel, data))
        elif component == "proxy":
            proxy = os.path.join(REPO, "proxy")
            for name in ("kiro_mcp_proxy.py", "proxy.example.json", "README.md"):
                path = os.path.join(proxy, name)
                if os.path.isfile(path):
                    items.append(("tools/kiro-mcp-proxy/" + name, read_bytes(path)))
        return items

    def tree(self, sub, suffix):
        root = os.path.join(SRC, sub)
        out = []
        if not os.path.isdir(root):
            return out
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
            for name in sorted(filenames):
                if name.startswith(".env") or name.endswith((".pyc", ".bak")):
                    continue
                if suffix and not name.endswith(suffix):
                    continue
                full = os.path.join(dirpath, name)
                rel = os.path.relpath(full, SRC).replace(os.sep, "/")
                if rel in REPO_SPECIFIC:
                    continue
                out.append((rel, read_bytes(full)))
        return out

    def render_hook(self, data):
        """Point hook commands at the detected Python and, for user scope, an absolute script path."""
        text = data.decode("utf-8")

        def repl(match):
            rel = match.group(1)
            if self.scope == "user":
                script = self.dest(rel[len(".kiro/"):])
                return json_escape(self.python + ' "' + script + '"')
            return json_escape(self.python + " " + rel)

        return HOOK_CMD_RE.sub(repl, text).encode("utf-8")

    # ---- install --------------------------------------------------------
    def put(self, component, rel, data):
        path = self.dest(rel)
        new = sha256(data)
        prev = self.manifest["files"].get(rel, {}).get("sha256")
        if os.path.isfile(path):
            cur = sha256(read_bytes(path))
            if cur == new:
                self.note("skip", path, "up to date")
            else:
                if prev is not None and cur == prev:
                    self.note("update", path, "new version from repo")
                else:
                    self.backup(path)
                    self.note("update", path, "replaced (local edits kept in backup)")
                if not self.dry:
                    write_atomic(path, data)
        else:
            self.note("create", path)
            if not self.dry:
                write_atomic(path, data)
        if not self.dry:
            self.manifest["files"][rel] = {"sha256": new, "component": component}

    def install(self, components):
        for component in components:
            if component == "mcp":
                self.merge_mcp()
                continue
            items = self.collect(component)
            if not items:
                self.note("skip", component, "nothing to install")
            wanted = set()
            for rel, data in items:
                wanted.add(rel)
                self.put(component, rel, data)
            # Files we installed earlier that the repo no longer ships.
            for rel, meta in sorted(self.manifest["files"].items()):
                if meta.get("component") == component and rel not in wanted:
                    self.remove_file(rel, force=False, reason="no longer in repo")

    def merge_mcp(self):
        src_path = os.path.join(SRC, "settings", "mcp.json")
        path = self.dest("settings/mcp.json")
        src = json.loads(read_bytes(src_path).decode("utf-8"))
        existed = os.path.isfile(path)
        if existed:
            try:
                cur = json.loads(read_bytes(path).decode("utf-8"))
            except ValueError:
                raise InstallError("existing %s is not valid JSON; fix or remove it, nothing was changed" % path)
            if not isinstance(cur, dict):
                raise InstallError("existing %s is not a JSON object" % path)
        else:
            cur = {}
        servers = cur.setdefault("mcpServers", {})
        added = []
        for name, conf in src.get("mcpServers", {}).items():
            if name in servers:
                self.note("skip", path, "server '%s' already present, kept" % name)
                continue
            conf = dict(conf)
            conf["disabled"] = True
            servers[name] = conf
            added.append(name)
            if not self.dry:
                self.manifest["mcp_servers"][name] = sha256(
                    json.dumps(conf, sort_keys=True).encode("utf-8"))
        if not added:
            return
        if existed:
            self.backup(path)
        self.note("update" if existed else "create", path, "added disabled servers: " + ", ".join(added))
        if not self.dry:
            write_atomic(path, (json.dumps(cur, indent=2) + "\n").encode("utf-8"))

    # ---- uninstall ------------------------------------------------------
    def remove_file(self, rel, force, reason):
        path = self.dest(rel)
        meta = self.manifest["files"].get(rel, {})
        if not os.path.isfile(path):
            self.note("skip", path, "already gone")
        else:
            cur = sha256(read_bytes(path))
            if cur == meta.get("sha256"):
                self.note("remove", path, reason)
                if not self.dry:
                    os.unlink(path)
            elif force:
                self.backup(path)
                self.note("remove", path, "modified locally, removed with --force")
                if not self.dry:
                    os.unlink(path)
            else:
                self.note("keep", path, "modified locally, not removed (use --force to back up and remove)")
                return
        if not self.dry:
            self.manifest["files"].pop(rel, None)
            self.prune(os.path.dirname(path))

    def prune(self, directory):
        root = os.path.abspath(self.kiro)
        directory = os.path.abspath(directory)
        while directory.startswith(root + os.sep):
            try:
                os.rmdir(directory)
            except OSError:
                break
            directory = os.path.dirname(directory)

    def uninstall(self, components, explicit):
        for rel, meta in sorted(self.manifest["files"].items()):
            if explicit and meta.get("component") not in components:
                continue
            self.remove_file(rel, self.args.force, "installed by this tool, unmodified")
        if (not explicit) or "mcp" in components:
            self.unmerge_mcp()

    def unmerge_mcp(self):
        names = dict(self.manifest["mcp_servers"])
        if not names:
            return
        path = self.dest("settings/mcp.json")
        if not os.path.isfile(path):
            if not self.dry:
                self.manifest["mcp_servers"].clear()
            return
        try:
            cur = json.loads(read_bytes(path).decode("utf-8"))
        except ValueError:
            raise InstallError("existing %s is not valid JSON; fix or remove it, nothing was changed" % path)
        if not isinstance(cur, dict) or not isinstance(cur.get("mcpServers", {}), dict):
            raise InstallError("existing %s is not a JSON object with an mcpServers object" % path)
        servers = cur.get("mcpServers", {})
        removed = []
        for name, digest in names.items():
            conf = servers.get(name)
            if conf is None:
                continue
            if sha256(json.dumps(conf, sort_keys=True).encode("utf-8")) == digest or self.args.force:
                removed.append(name)
            else:
                self.note("keep", path, "server '%s' was edited, kept" % name)
        if removed:
            self.backup(path)
            self.note("update", path, "removed servers: " + ", ".join(removed))
            for name in removed:
                servers.pop(name, None)
            if not self.dry:
                if not servers and set(cur.keys()) <= {"mcpServers"}:
                    os.unlink(path)
                else:
                    write_atomic(path, (json.dumps(cur, indent=2) + "\n").encode("utf-8"))
        if not self.dry:
            for name in names:
                if name in removed or name not in servers:
                    self.manifest["mcp_servers"].pop(name, None)

    # ---- reporting ------------------------------------------------------
    def report(self, components, uninstall):
        print("Kiro config %s (%s scope, target %s)%s" % (
            "uninstall" if uninstall else "install", self.scope, self.kiro,
            "  [DRY RUN, nothing written]" if self.dry else ""))
        if not uninstall:
            print("Python launcher for hooks: %s" % self.python)
        order = ["create", "update", "backup", "remove", "keep", "skip"]
        counts = {}
        for verb, path, detail in self.actions:
            counts[verb] = counts.get(verb, 0) + 1
            if verb == "skip" and not self.args.verbose:
                continue
            print("  %-7s %s%s" % (verb, path, ("  (" + detail + ")") if detail else ""))
        print("Summary: " + ", ".join("%d %s" % (counts.get(v, 0), v) for v in order))
        if uninstall:
            return
        print("")
        print("Manual steps:")
        print("  1. Export the environment variables the MCP servers reference (see .env.example):")
        if os.name == "nt":
            print("       setx GITLAB_TOKEN <value>   (PowerShell, then restart Kiro)")
        else:
            print("       export GITLAB_TOKEN=<value> (add to your shell profile)")
        print("  2. In Kiro settings add those variable NAMES to 'Mcp Approved Env Vars'.")
        print("  3. Open the project in Kiro and trust the workspace.")
        print("  4. Edit ~/.kiro/settings/mcp.json (or the workspace copy), set the GitLab host and")
        print("     \"disabled\": false only on servers you use. Sign in per account where a server uses OAuth.")
        if "hooks" in components and self.scope == "user":
            print("  Note: global hooks in ~/.kiro/hooks are documented for Kiro CLI V3 only. The Kiro IDE may")
            print("  not load them (unverified). For the IDE use: --scope workspace --target <project> --components hooks")
        if "agents" in components and self.scope == "user":
            print("  Note: agents use relative file:// resources; whether they resolve from ~/.kiro/agents is unverified.")


def parse_args(argv):
    p = argparse.ArgumentParser(description="Install the Kiro configuration from this repo.")
    p.add_argument("--scope", choices=["user", "workspace"], default="user")
    p.add_argument("--target", help="workspace directory for --scope workspace (default: current directory)")
    p.add_argument("--components", help="comma list of: " + ",".join(ALL_COMPONENTS)
                   + " (default: " + ",".join(DEFAULT_COMPONENTS) + ")")
    p.add_argument("--dry-run", action="store_true", help="show planned actions, write nothing")
    p.add_argument("--uninstall", action="store_true", help="remove unmodified files this tool installed")
    p.add_argument("--force", action="store_true", help="with --uninstall, also remove locally modified files (backed up first)")
    p.add_argument("--yes", "-y", action="store_true", help="do not ask for confirmation")
    p.add_argument("--update", action="store_true", help="git pull --ff-only in the repo clone, then install")
    p.add_argument("--python", help="Python launcher to write into hook commands (default: detected)")
    p.add_argument("--verbose", "-v", action="store_true", help="also list unchanged files")
    return p.parse_args(argv)


def run_update(argv):
    if not os.path.isdir(os.path.join(REPO, ".git")):
        raise InstallError("--update needs a git clone of the repository (no .git in %s)" % REPO)
    git = shutil.which("git")
    if not git:
        raise InstallError("--update needs git on PATH")
    print("Updating %s with git pull --ff-only" % REPO)
    res = subprocess.run([git, "-C", REPO, "pull", "--ff-only"])
    if res.returncode != 0:
        raise InstallError("git pull --ff-only failed (local changes or diverged branch); nothing installed")
    rest = [a for a in argv if a != "--update"]
    # Re-run so the freshly pulled installer is the one that executes.
    return subprocess.call([sys.executable, os.path.abspath(__file__)] + rest)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = parse_args(argv)
    try:
        if args.update:
            return run_update(argv)
        explicit = args.components is not None
        components = [c.strip() for c in (args.components or ",".join(DEFAULT_COMPONENTS)).split(",") if c.strip()]
        bad = [c for c in components if c not in ALL_COMPONENTS]
        if bad:
            print("error: unknown component(s): %s" % ", ".join(bad), file=sys.stderr)
            return 2
        if args.target and args.scope != "workspace":
            print("error: --target requires --scope workspace", file=sys.stderr)
            return 2
        if not os.path.isdir(SRC):
            raise InstallError("source directory not found: " + SRC)
        inst = Installer(args)
        if not args.dry_run and not args.yes:
            if not sys.stdin.isatty():
                print("error: not interactive; pass --yes to proceed or --dry-run to preview", file=sys.stderr)
                return 2
            answer = input("%s Kiro config in %s? [y/N] " % (
                "Uninstall" if args.uninstall else "Install", inst.kiro))
            if answer.strip().lower() not in ("y", "yes"):
                print("Aborted.")
                return 1
        if args.uninstall:
            inst.uninstall(components, explicit)
        else:
            inst.install(components)
        inst.save_manifest()
        inst.report(components, args.uninstall)
        return 0
    except InstallError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
