# pyle: Python Lean Evaluator

Python bindings for Lean code evaluation, with an optional patched Lean runtime.

## Install

Download the wheels matching your platform and Python version from
[GitHub Releases](https://github.com/offendo/pyle/releases). For stock Pyle:

```sh
uv pip install ./pyle-*.whl
```

To enable patches, also install the matching companion wheel:

```sh
uv pip install ./pyle_lean_runtime-*.whl
```

Both use the same API:

```python
import pyle

response, duration_ms, cache = pyle.evaluate("import Lean\n#eval 2 + 2")
print(response["messages"])

# Responses are dictionaries. A sequence returns lists in input order.
responses, durations_ms, cache = pyle.evaluate(
    ["import Lean\n#eval 2 + 2", "import Lean\n#eval 3 + 3"], n_workers=2
)
```

For repeated calls, `Evaluator` manages the import cache and default options:

```python
with pyle.Evaluator(timeout=5000, n_workers=4) as lean:
    response, duration_ms = lean.evaluate("import Lean\n#eval 2 + 2")
    responses, durations_ms = lean.evaluate(
        ["import Lean\n#eval 3 + 3", "import Lean\n#eval 4 + 4"]
    )
    response, duration_ms = lean.evaluate("#check Nat", timeout=1000)
    lean.clear_cache()
```

`timeout`, `n_workers`, and `return_info_tree` can be overridden per call.
`cache_size` sets the maximum number of cached import headers (default 5).
Declarations in source bodies do not carry over between evaluations. Exiting the
context closes the evaluator and releases its cache; it does not unload Lean.
You can also create an evaluator without `with` and call `close()` explicitly.
Instances share the process's Lean toolchain and module search paths; use the
Lake environment described below for external projects.

Pyle automatically selects the patched runtime when its companion package is
installed. The `patched` extra expresses the same dependency as
`pyle-lean-runtime==4.34.0.1`; pip can resolve it when the companion wheel is
available on the configured index or through `--find-links`. Wheels can also be
installed directly using their GitHub Release asset URLs.

The release configuration targets **CPython 3.13** on:

| Platform | Architecture | Minimum system target |
| --- | --- | --- |
| Linux | x86_64 | glibc 2.34 |
| Linux | ARM64 / aarch64 | glibc 2.34 |
| macOS | Intel / x86_64 | macOS 15 |
| macOS | Apple Silicon / arm64 | macOS 15 |

These are the configured release targets; the new ARM and macOS runtime paths
still need their first CI builds. Windows, 32-bit ARM, and universal2 wheels are
not configured. Additional Python versions can be added to `tool.cibuildwheel.build`.

Portable wheels include Lean's shared libraries, standard compiled modules, IR,
and upstream license notices. They do not require an external Lean installation
at runtime and do not bundle Mathlib. The full standard module tree makes the
Pyle wheel large.

## Build locally

Install the matching toolchain first:

```sh
elan toolchain install leanprover/lean4:v4.34.0
```

Then use uv:

```sh
uv build                         # Pyle source distribution and wheel
uv build --all-packages --wheel   # Pyle and patched-runtime wheels
uv build runtime                 # Patched runtime source distribution and wheel
```

The repository is a uv workspace containing both packages. uv calls
scikit-build-core, which runs CMake and packages its installed files into a wheel.
Pyle's CMake build invokes Lake. The runtime's CMake build downloads checksum-pinned
sources, applies the patches to private copies, and links against the matching
Lean release archives. It leaves the installed toolchain untouched.

Builds require Git and native build tools. The runtime also requires Make, Perl,
`patch`, and an archive tool. On macOS, install Xcode Command Line Tools. Python
build dependencies and CMake are provided by the build backend. Initial builds
need network access. `PYLE_BUILD_JOBS` limits parallel runtime compilation.

Wheel builds bundle Lean by default on the four supported platform/architecture
combinations. Local wheels use the host's ABI baseline; they are not automatically
repaired or certified as manylinux wheels. For a small development wheel that
uses the existing Lean installation:

```sh
uv build --wheel -Ccmake.define.PYLE_PORTABLE_WHEEL=OFF
```

Editable installs also use the external toolchain. Keep that toolchain installed
at the same path. The development-only `PYLE_LEAN_RUNTIME_DIR` override requires
`PYLE_PORTABLE_WHEEL=OFF` when building a wheel.

For a standalone patched-runtime build:

```sh
cmake -S runtime -B build/runtime
cmake --build build/runtime --parallel 4
```

The output is `build/runtime/runtime/libleanshared.so` on Linux or
`libleanshared.dylib` on macOS, with version/commit metadata. The symbol-cache patch
is the default. The experimental completed-task patch is local-build opt-in via
`PYLE_PATCH_TASKS=1` and is not enabled for releases.

## Release builds

The build responsibilities are kept in these files:

| File | Responsibility |
| --- | --- |
| `pyproject.toml` | Pyle metadata, uv workspace, and shared cibuildwheel settings |
| `CMakeLists.txt` | Lake build, Python extension, and bundled Lean installation |
| `runtime/pyproject.toml` | Python-independent patched-runtime wheel |
| `runtime/CMakeLists.txt` | Dependency downloads, patching, compilation, and linking |
| `.github/workflows/release.yml` | Native runner matrix and GitHub Release upload |
| `tests/smoke_install.py` | Installed-wheel checks for stock and patched runtimes |

The patches, checksum manifest, and Linux libc++ configuration remain together
under `runtime/`. There are no custom shell build wrappers or separate release
Python scripts.

cibuildwheel uses `build[uv]`: the standard Python build frontend with uv installing
isolated build dependencies. This avoids interpreting the repository's `python/`
source directory as a Python interpreter. Local `uv build` commands are unchanged.
It supplies manylinux containers on
Linux, repairs wheel dependencies with auditwheel or delocate, and runs the
installed-wheel checks. Each platform builds the companion runtime first, then
checks Pyle with the stock runtime, with the patched runtime, and after removing
the companion package. The smoke check removes Lean/project environment overrides
and hides Lean and compiler commands from its process's PATH.

All four architectures use native GitHub runners, rather than cross compilation
or emulation. Linux uses manylinux 2.34 because Lean 4.34's bundled compiler needs
a newer glibc than manylinux 2.28 provides. macOS wheels target version 15 to match
the upstream release build environment. The runtime uses bundled LLVM/libc++ on
Linux and Apple Clang/system libc++ on macOS, following Lean's upstream build.

To try a release build, commit the workflow and supporting files, then select
**Release wheels → Run workflow** in GitHub Actions. Manual runs upload wheel
artifacts without publishing a release.

To publish, bump Pyle's version with uv, commit it, and push to `main`:

```sh
uv version --bump patch
git add pyproject.toml uv.lock
git commit -m "Bump Pyle version"
git push origin main
```

The workflow compares `project.version` in `pyproject.toml` before and after the
push. If it changed, the workflow creates the matching `v<version>` tag at the
pushed commit, then builds and publishes in the same workflow run. Other edits to
`pyproject.toml` do not start a release build. Changing only the runtime's version
does not create a release; bump Pyle's version as well when releasing that change.

Manual `v<version>` tag pushes remain supported. Tags are never moved to a different
commit. If a build fails after the tag is created, rerun the failed workflow to
retry that release. Manual **Run workflow** builds continue to skip publication.
No personal access token or additional tagging script is required.

The workflow publishes both wheels for each architecture plus `SHA256SUMS` only
after every matrix job succeeds. The runtime's version must match the exact
requirement in the `patched` extra; bump both when changing distributed patches.
Existing releases are not overwritten. This setup uses direct GitHub Release
asset URLs and does not need GitHub Pages.

For local cibuildwheel builds, run on the intended architecture; Linux requires
Docker. The workflow's two build commands can also be run locally:

```sh
CIBW_TEST_SKIP='*' uvx --from 'cibuildwheel[uv]==3.4.0' cibuildwheel runtime --config-file pyproject.toml --output-dir wheelhouse/runtime
uvx --from 'cibuildwheel[uv]==3.4.0' cibuildwheel . --output-dir wheelhouse/pyle
```

The companion's checks are deferred to the second command so both installed
wheels are exercised together.

## Other Lean projects and Mathlib

Pyle respects `LEAN_PATH`, read when Pyle is imported. Use a project built with
Lean 4.34.0 and launch your Python interpreter through that project's Lake
environment:

```sh
cd /path/to/lean-project
lake build
lake env /path/to/python-project/.venv/bin/python /path/to/python-project/main.py
```

For Mathlib, build the required modules or fetch the matching Mathlib cache first.
Lake supplies import paths for the project and its dependencies; Pyle supplies
its bundled standard library. Incompatible Lean/runtime versions raise an import
error. Start a fresh Python process if a different Lean runtime was already loaded.
