#!/usr/bin/env bash
# Optional convenience entry point; CMake owns the complete runtime build.
set -euo pipefail
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
if [[ "${1:-}" == --help ]]; then
    cat <<'HELP'
Usage: ./patch-lean.sh [CMake configure options]

CMake downloads pinned dependencies, generates headers, and builds the patched
Lean runtime. Requires the official Lean 4.34.0 x86_64 Linux toolchain via elan.

Environment:
  PYLE_LEAN_RUNTIME_DIR  Output directory (default: build/lean-runtime-4.34.0)
  PYLE_PATCH_CACHE       Download cache (default: ~/.cache/pyle/patch-inputs)
  PYLE_BUILD_JOBS        Parallel compiler jobs (default: 8)
  PYLE_PATCH_TASKS=1     Enable the experimental completed-task patch
  LEAN_VERSION          Must be 4.34.0 (the default)

Example: ./patch-lean.sh -DPYLE_PATCH_TASKS=ON
Normal uv installs with pyle[patched] invoke CMake directly; this script is optional.
HELP
    exit 0
fi
output="${PYLE_LEAN_RUNTIME_DIR:-$script_dir/build/lean-runtime-4.34.0}"
mkdir -p -- "$output"
output="$(cd -- "$output" && pwd)"
cmake -S "$script_dir/runtime" -B "$output/cmake" "-DPYLE_RUNTIME_OUTPUT_DIR=$output" "$@"
cmake --build "$output/cmake" --parallel "${PYLE_BUILD_JOBS:-8}"
