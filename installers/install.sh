#!/usr/bin/env bash
# Launcher for install.py (macOS, Linux, Git Bash/WSL). All flags are passed through:
#   --scope user|workspace  --target DIR  --components a,b  --dry-run  --uninstall
#   --force  --yes  --update  --python CMD  --verbose
# Exits non-zero on failure.
set -eu

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

py=""
for candidate in python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 \
     && [ "$("$candidate" -c 'import sys; print(sys.version_info[0])' 2>/dev/null || true)" = "3" ]; then
    py="$candidate"
    break
  fi
done
if [ -z "$py" ]; then
  echo "error: Python 3 not found on PATH (tried python3, python). Install Python 3.8 or newer." >&2
  exit 1
fi

exec "$py" "$here/install.py" "$@"
