#!/usr/bin/env bash
# This is also run automatically by the pyle[patched] runtime package build.
set -euo pipefail
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec bash "$script_dir/runtime/patch-lean.sh" "$@"
