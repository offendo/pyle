# Contributing to Pyle

For installation and usage, see [README.md](README.md).

## Development setup

Install Git, uv, elan, and a C/C++ toolchain. On macOS, install Xcode Command Line
Tools. The optional patched runtime also needs Make, Perl, and `patch`. Initial
native builds download dependencies and need network access.

From the repository root:

```sh
elan toolchain install "$(cat lean-toolchain)"
uv venv --python 3.13
uv pip install -e . -e python pytest
```

This installs both the compiled backend and Python frontend in editable mode.
Python edits take effect directly; rerun the install command after changing
C++, Lean code, or build configuration. Editable backends use the external Lean
toolchain, which must remain installed at the same path.

## Project layout

| Location | Responsibility |
| --- | --- |
| `python/pyle/` | Python API and managed `Evaluator` |
| `python/pyproject.toml` | Pure Python `pyle` package, built with Hatchling |
| `pyle_backend/` | Native loader and generated toolchain settings |
| Root `pyproject.toml` and `CMakeLists.txt` | `pyle-backend` package, built with scikit-build-core |
| `Pyle/`, `Pyle.lean`, and `lakefile.lean` | Lean evaluator and Lake build |
| `lib/` and `include/pyle/` | C++ bindings, cache, and thread pool |
| `runtime/` | Optional `pyle-lean-runtime` package, patches, and source checksums |
| `tests/` | Evaluation, packaging, runtime, and release regression checks |
| `.github/workflows/` | Source-install checks and independent release workflows |

The frontend, backend, and optional runtime are members of one uv workspace.
The backend contains all Lean-dependent compiled code. Its generated
`toolchain.py` identifies the exact Lean version, commit, and module location.

The frontend checks backend interface compatibility before loading native code.
Compatible backend revisions need no frontend rebuild. An incompatible interface
change needs a frontend update and matching interface-version declarations in
the backend package and native extension.

## Building packages

The frontend build requires neither Lean nor CMake:

```sh
uv build --package pyle
```

Build the backend, optional runtime, or all workspace wheels:

```sh
uv build --package pyle-backend
uv build --package pyle-lean-runtime
uv build --all-packages --wheel
```

Outputs go to `dist/`. The backend build invokes CMake and Lake. Portable wheels
bundle stock Lean's shared libraries, compiled standard modules, IR, and license
notices. A smaller development wheel can use the external toolchain:

```sh
uv build --package pyle-backend --wheel -Ccmake.define.PYLE_PORTABLE_WHEEL=OFF
```

The patched runtime downloads checksum-pinned sources and patches private copies;
it leaves the installed toolchain untouched. `PYLE_BUILD_JOBS` limits runtime
compilation concurrency. The native-symbol-cache patch is enabled for releases.
The experimental completed-task patch is local-build opt-in via `PYLE_PATCH_TASKS=1`.

To discard CMake build outputs and caches, delete `build/`. Delete `dist/` to
remove built packages. `lake clean` cleans the Lean build outputs.

## Testing

After installing both editable packages:

```sh
.venv/bin/python -m pytest tests -q
.venv/bin/python tests/smoke_install.py --runtime stock
```

For installed-wheel checks, use a separate environment and run outside the
checkout so source files cannot shadow the installed packages:

```sh
uv venv /tmp/pyle-check --python 3.13
uv pip install --python /tmp/pyle-check/bin/python dist/pyle-*.whl dist/pyle_backend-*.whl
cd /tmp
/tmp/pyle-check/bin/python /path/to/pyle-checkout/tests/smoke_install.py --runtime stock
```

To check runtime selection, install the companion runtime wheel into that
environment and rerun the smoke check with `--runtime patched`. Remove it and
rerun with `--runtime stock` to check restoration.

Source-install CI covers Linux/macOS and Python 3.10/3.13, including installation
from source distributions and patched-runtime installation. Native release
builds cover CPython 3.13 on Linux x86_64/aarch64 and macOS Intel/Apple Silicon.
Linux wheels use manylinux 2.34; macOS wheels target version 15. Builds use native
runners, auditwheel/delocate repair, and stock/patched/restored-stock smoke checks.

For local cibuildwheel checks, use the intended native architecture. Linux needs
Docker. Build the runtime first, then the backend; backend tests install the
frontend separately:

```sh
CIBW_TEST_SKIP='*' uvx --from 'cibuildwheel[uv]==3.4.0' cibuildwheel runtime --config-file pyproject.toml --output-dir wheelhouse/runtime
uvx --from 'cibuildwheel[uv]==3.4.0' cibuildwheel . --output-dir wheelhouse/backend
```

## Versioning

Each component has an independent version:

- **Frontend:** version the Python API in `python/pyproject.toml`.
- **Backend:** use `<Lean version>.<backend revision>` in the root `pyproject.toml`.
  For example, a C++ fix can move `4.34.0.1` to `4.34.0.2` without changing Lean.
- **Patched runtime:** use `<Lean version>.<runtime revision>` in
  `runtime/pyproject.toml`. Change it only when the distributed runtime changes.

Bump the frontend with:

```sh
uv version --package pyle --bump patch
```

Set backend/runtime versions explicitly:

```sh
uv version --package pyle-backend VERSION
uv version --package pyle-lean-runtime VERSION
```

Replace `VERSION` with the intended version. Avoid generic minor bumps for these
packages: their first three components identify Lean's version.

The backend's exact `patched` requirement must match the runtime package version.
The frontend delegates its `patched` extra to the backend and needs no exact
runtime pin. A C++-only backend revision can keep the existing runtime version.

When upgrading Lean, coordinate `lean-toolchain`, Mathlib's Lake pin and manifest,
cibuildwheel toolchains, runtime source commits/checksums, compiler assumptions,
and patch compatibility. Backend interface compatibility does not make different
Lean toolchains interchangeable.

## Releasing

| Workflow | Version source | Tag | Assets |
| --- | --- | --- | --- |
| Release Python frontend | `python/pyproject.toml` | `v<VERSION>` | Pure Python wheel, source archive, checksums |
| Release backend | Root `pyproject.toml` | `backend-v<VERSION>` | Backend/runtime wheels for four platforms, checksums |

Commit the changed version files and `uv.lock`, then push to `main`. Each workflow
checks only its component's version change, creates its tag, builds, and publishes
a GitHub release after successful checks. A frontend-only release does not rebuild
the backend. Matching manually pushed tags also trigger releases. Packages are
published to GitHub Releases, not PyPI.

A runtime-only change also needs a backend revision bump to trigger its release:
the runtime is attached to backend releases rather than published separately.

### Trying or retrying a release

**Run workflow** builds and uploads artifacts without publishing by default.
To publish manually, select `main` and enable **Publish**.

After fixing a CI failure, retry the **same unpublished version**:

```sh
gh workflow run release-backend.yml --ref main -f publish=true
```

For a frontend retry, use `release.yml` instead. If the failed run left a tag on
an older commit, the retry moves it only when no GitHub release exists for that
tag. Published release tags are immutable. Start a new manual run to include a
CI fix; rerunning an old Actions run uses its original commit and workflow.

For workflow-only fixes, leave package versions unchanged.
