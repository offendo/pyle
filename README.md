# pyle: Python Lean Evaluator

Native Python bindings for Lean code evaluation.

## Install

First install the matching Lean toolchain with elan:

```sh
elan toolchain install leanprover/lean4:v4.34.0
```

Then install Pyle with uv:

```sh
uv pip install "pyle @ git+https://github.com/offendo/pyle"
# Or add it to a uv project:
uv add "pyle @ git+https://github.com/offendo/pyle"
```

To use the patched Lean runtime, include the `patched` extra instead:

```sh
uv pip install "pyle[patched] @ git+https://github.com/offendo/pyle"
# Or:
uv add "pyle[patched] @ git+https://github.com/offendo/pyle"
```

Both installations use the same Python API:

```python
import json
import pyle

response, duration_ms, cache = pyle.evaluate("import Lean\n#eval 2 + 2")
print(json.loads(response))
```

Source installs require Git and a C/C++ compiler with C++17 support. The patched
extra additionally requires Bash, Make, Perl, `patch`, and `ar`. Python build
dependencies and CMake are provisioned by the build backend. First builds
require network access. Stock installs support Linux and macOS; the patched
extra currently supports the official Lean 4.34.0 **x86_64 Linux** toolchain only.
Windows source installs are not supported.

## What the patched extra does

The extra installs the companion `pyle-lean-runtime` package from this repository's
`runtime/` directory. During its wheel build CMake downloads
checksum-pinned Lean, mimalloc, libc++, GMP, libuv, and OpenSSL sources, generates
the dependency headers, and builds a private patched `libleanshared.so`.
It reuses the installed Lean archives rather than rebuilding the entire compiler.
No system development packages, custom header paths, or administrator privileges
are needed. CMake manages dependency downloads in the build directory and reuses
them when that directory is retained. Fresh isolated wheel builds download them
again.

The runtime wheel contains the shared library and its Lean version/commit metadata.
`import pyle` automatically loads it before the native extension. No separate
import, environment setup, or shell script invocation is required. Incompatible
runtime/toolchain combinations raise an import error. The installed elan toolchain
is left untouched. If another Lean runtime has already loaded in the process,
start a fresh process before importing Pyle.

The symbol-cache patch is enabled by default. The experimental completed-task
patch is opt-in (`PYLE_PATCH_TASKS=1` during the runtime build) because benchmarks
have shown a serial performance regression. If changing that build option for
an existing install, rebuild/reinstall `pyle-lean-runtime` with caching disabled.

Pyle still uses the Lean installation selected at build time for standard module
lookup. Keep it installed at the same location. These source-built wheels depend
on the local toolchain and are not portable PyPI wheels. Rebuild if the toolchain
moves or changes. Changing the active elan default does not change the toolchain
used by an existing installation.

## Other Lean projects and Mathlib

Pyle respects `LEAN_PATH`. For Mathlib or another project's modules, use a project
with the same Lean version, build its modules (or fetch its Mathlib cache), then:

```sh
lake env python your_script.py
```

Installing Pyle does not bundle Mathlib's compiled modules. Pyle can evaluate
standard Lean code from any directory without `lake env`.

## Build locally

```sh
uv build
# Build the optional runtime package separately:
uv build runtime
```

For a standalone patched runtime build, use CMake directly:

```sh
cmake -S runtime -B build/patched-runtime
cmake --build build/patched-runtime --parallel 8
```

The shared library and metadata are written to `build/patched-runtime/runtime/`.
CMake manages downloads, header generation, patching, incremental compilation,
linking, and installation. `./patch-lean.sh` is an optional convenience wrapper
around these same two commands. `./patch-lean.sh --help` lists environment overrides
for the output directory, download cache, parallel jobs, and experimental patch. The
manual `PYLE_LEAN_RUNTIME_DIR` CMake override remains available for development;
normal `[patched]` installs do not need it.
