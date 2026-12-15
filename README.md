# pyle: Python Lean Evaluator

Evaluate Lean code from Python, with cached imports and parallel batch evaluation.
The Python interface and compiled backend have independent builds and releases.

## Install

Download matching wheels from [GitHub Releases](https://github.com/offendo/pyle/releases):

- **Pyle `v1.0.3`**: the small, platform-independent `pyle` Python wheel.
- **Backend `backend-v4.34.0.1`**: the `pyle_backend` wheel for your Python version
  and platform. This includes Lean, the compiled Pyle modules, and the C++ bindings.
- **Optional patched runtime**: install its companion wheel from the backend
  release to enable the native-symbol-cache patch.

Install the frontend and backend together:

```sh
uv pip install ./pyle-1.0.3-py3-none-any.whl ./pyle_backend-*.whl
```

The frontend declares a dependency on `pyle-backend`; provide the backend wheel
locally, through `--find-links`, or on your configured package index. Releases
are uploaded to GitHub, not PyPI. The frontend retains its existing Python package
dependencies, which the installer resolves normally.

```python
import pyle

response, duration_ms, cache = pyle.evaluate("import Lean\n#eval 2 + 2")
print(response["messages"])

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

Responses are dictionaries. Batch responses and durations preserve input order.
`timeout` is in milliseconds; 0 disables it. `timeout`, `n_workers`, and
`return_info_tree` can be overridden per call. `cache_size` limits cached import
headers (default 5). Body declarations do not carry over between evaluations.
Context exit or `close()` releases the evaluator's cache, without unloading Lean.

Importing `pyle` does not load Lean. The first evaluation or parsing call validates
backend interface compatibility, loads the selected runtime, and initializes the
native extension. An incompatible installed backend fails before its native code
is loaded. A running process keeps that backend; restart Python after replacing it.

## Versioning and package layout

| Component | Build configuration | Version | Contents |
| --- | --- | --- | --- |
| `pyle` | `python/pyproject.toml` | `1.0.3` | Python API and `Evaluator` |
| `pyle-backend` | root `pyproject.toml`, `CMakeLists.txt`, Lake | `4.34.0.1` | Lean modules, C++ cache/thread pool, native extension, bundled stock Lean |
| `pyle-lean-runtime` | `runtime/pyproject.toml` | `4.34.0.1` | Optional patched runtime |

Backend versions have the form `<Lean version>.<backend revision>`. A C++ cache
fix can release backend `4.34.0.2` while the frontend stays at `1.0.3` and the
patched runtime stays at `4.34.0.1`. A runtime patch change requires its own version
bump and an update to the backend's exact `patched` requirement. The frontend's
`patched` extra delegates to the backend, so it contains no exact runtime pin.

The frontend and backend currently share **backend interface version 1**. Both
the backend package and native extension declare this interface. Compatible
backend revisions need no frontend rebuild; incompatible interface changes need
an updated frontend. Interface compatibility does not make Lean versions
interchangeable: the backend must still match the project's Lean toolchain.

The backend import package lives directly in `pyle_backend/`; its generated
`toolchain.py` records the exact Lean version, commit, and module location.
The frontend's sources live in `python/pyle/`. Both are members of one uv
workspace, along with the optional runtime.

These are installable packages with independent releases. Automatic project
selection, a downloadable backend catalog/cache, and worker-process isolation
are not implemented by this packaging split. Install and lock the desired backend
revision using uv; `uv.lock` records the selected revision for reproducibility.

## Backend platforms

Native release builds target **CPython 3.13** on:

| Platform | Architecture | Minimum system target |
| --- | --- | --- |
| Linux | x86_64 | glibc 2.34 |
| Linux | ARM64 / aarch64 | glibc 2.34 |
| macOS | Intel / x86_64 | macOS 15 |
| macOS | Apple Silicon / arm64 | macOS 15 |

The frontend wheel is pure Python and independent of platform. A usable
installation also requires a backend built for its Python version and platform.
Windows, musl, 32-bit ARM, and universal2 backend wheels are not configured.

Portable backends bundle Lean shared libraries, standard compiled modules, IR,
and upstream license notices. They need no external Lean installation at runtime
and do not bundle Mathlib. The optional patched-runtime wheel is Python-independent
but must match the backend's Lean version and commit exactly. An installed broken
or incompatible patched runtime raises an error rather than silently falling back.

## Build locally

Build the frontend without installing Lean, CMake, or a C++ compiler:

```sh
uv build --package pyle
```

Build the backend with its matching Lean toolchain:

```sh
elan toolchain install leanprover/lean4:v4.34.0
uv build --package pyle-backend
```

Other useful commands from the repository root:

```sh
uv build --package pyle-lean-runtime
uv build --all-packages --wheel
uv pip install -e . -e python
```

For a small development backend wheel that uses the installed Lean toolchain:

```sh
uv build --package pyle-backend --wheel -Ccmake.define.PYLE_PORTABLE_WHEEL=OFF
```

The root scikit-build-core build invokes CMake and Lake. The frontend uses
Hatchling and never invokes the native build. Backend source distributions
include the native build inputs; frontend source distributions contain only the
frontend package and metadata. The optional runtime downloads checksum-pinned
sources and patches private copies, leaving the installed toolchain untouched.

Native builds need Git and native build tools; runtime builds also need Make,
Perl, and `patch`. On macOS, install Xcode Command Line Tools. Initial native builds
need network access. `PYLE_BUILD_JOBS` limits runtime compilation concurrency.
The experimental completed-task patch remains local-build opt-in via
`PYLE_PATCH_TASKS=1` and is not enabled for releases.

## Release builds

There are two independent release workflows:

| Workflow | Version source | Release tag | Assets |
| --- | --- | --- | --- |
| Release Python frontend | `python/pyproject.toml` | `v1.0.3` | Pure Python wheel, source archive, checksums |
| Release backend | root `pyproject.toml` | `backend-v4.34.0.1` | Backend and patched-runtime wheels for all four platforms, checksums |

To release a Python change, bump only the frontend:

```sh
uv version --package pyle --bump patch
```

For a Lean or C++ change, set the appropriate backend version:

```sh
uv version --package pyle-backend 4.34.0.2
```

Commit the version file and `uv.lock`, then push to `main`. Each workflow checks
only its component's version change. A backend-only revision does not release
Pyle, and a frontend-only revision does not compile or release a backend. The
workflows create immutable tags and publish in the same run after successful
builds. Matching manually pushed tags also work. Existing releases are not
replaced; failed tagged builds can be rerun.

Manual **Run workflow** builds upload artifacts without publishing. Frontend
builds run without Lean and test missing/incompatible backend handling. Backend
builds use native runners, manylinux containers on Linux, and wheel repair with
auditwheel/delocate. They install the frontend separately and test stock,
patched, and restored-stock runtime selection outside the checkout.

The companion runtime is rebuilt and attached to backend releases. Its version
is independent of the backend revision, so a C++-only fix does not require a
runtime version bump. Changing only the runtime version requires a backend
version bump to publish a new backend release.

Local cibuildwheel builds use the same configuration:

```sh
CIBW_TEST_SKIP='*' uvx --from 'cibuildwheel[uv]==3.4.0' cibuildwheel runtime --config-file pyproject.toml --output-dir wheelhouse/runtime
uvx --from 'cibuildwheel[uv]==3.4.0' cibuildwheel . --output-dir wheelhouse/backend
```

## Other Lean projects and Mathlib

Use a project built with the backend's exact Lean version, currently 4.34.0.
Launch Python through that project's Lake environment **before the first Pyle
call**, so Lean reads its module paths during initialization:

```sh
cd /path/to/lean-project
lake build
lake env /path/to/python-project/.venv/bin/python /path/to/script.py
```

For Mathlib, build the required modules or fetch the matching cache with
`lake exe cache get`. Lake supplies the project and dependency import paths;
the backend supplies its standard library. Instances currently share one
process-wide runtime and search path. Start a fresh Python process when changing
Lean versions or reloading changed imported modules.
