#!/usr/bin/env bash
# Pull the latest repo (git pull --ff-only) and rerun the installer. Extra flags are passed through.
# Example: bash installers/sync.sh --scope user
set -eu
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$here/install.sh" --update --yes "$@"
