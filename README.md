# Pyle: Python Lean Evaluator

Run Lean code from Python, reuse imported environments, and evaluate batches in
parallel.

## Installation

Download these wheels from [GitHub Releases](https://github.com/offendo/pyle/releases):

- The `pyle` Python wheel.
- A `pyle_backend` wheel matching your Python version, platform, and project's
  Lean version.

Install both into your environment:

```sh
uv pip install ./pyle-*.whl ./pyle_backend-*.whl
```

Or add them to a uv project:

```sh
uv add ./pyle-*.whl ./pyle_backend-*.whl
```

Packages are distributed through GitHub Releases. The backend bundles Lean's
runtime and standard library, so an external Lean installation is unnecessary
for standalone evaluation. Mathlib and other project libraries are separate.

Prebuilt backends target **CPython 3.13**:

| Platform | Architecture | Minimum requirement |
| --- | --- | --- |
| Linux | x86_64 or ARM64 | glibc 2.34 |
| macOS | Intel or Apple Silicon | macOS 15 |

To use the optional patched runtime, install the `pyle_lean_runtime` wheel from
that backend release. Pyle selects it automatically:

```sh
uv pip install ./pyle_lean_runtime-*.whl
```

## Usage

`Evaluator` manages imported environments across calls:

```python
import pyle

with pyle.Evaluator(timeout=5000, n_workers=4) as lean:
    response, duration_ms = lean.evaluate("import Lean\n#eval 2 + 2")
    print(response["messages"])

    responses, durations_ms = lean.evaluate([
        "import Lean\n#eval 3 + 3",
        "import Lean\n#eval 4 + 4",
    ])
```

A string returns one response dictionary and duration in milliseconds. A list
returns lists of responses and durations, in input order. Responses include
`messages`, `error`, `tactics`, and optional `trees`. Lean diagnostics appear in
`messages`; check their `severity` for compilation errors as well as `error`
for evaluation failures.

| Option | Default | Meaning |
| --- | --- | --- |
| `timeout` | `0` | Milliseconds per evaluation; 0 disables the timeout |
| `n_workers` | `1` | Number of batch workers |
| `cache_size` | `5` | Maximum number of cached import headers |
| `return_info_tree` | `False` | Include elaboration information trees |

Override `timeout`, `n_workers`, or `return_info_tree` on individual calls.
`lean.clear_cache()` releases cached imports. Evaluations share imported modules,
but definitions in one source body do not carry over to another call.

For direct control of the cache, use the module-level function:

```python
response, duration_ms, cache = pyle.evaluate("#check Nat")
response, duration_ms, cache = pyle.evaluate("#check Bool", state_cache=cache)
```

`pyle.parse_header_and_body(source)` returns the source's import header and body.

## Mathlib and local projects

The project's Lean toolchain must match the installed backend. Launch Python
through the project's Lake environment so Pyle can find its compiled modules:

```sh
cd /path/to/project
lake build
lake env /path/to/.venv/bin/python script.py
```

Then evaluate code with the relevant imports:

```python
with pyle.Evaluator() as lean:
    response, duration_ms = lean.evaluate(
        "import Mathlib\nimport LocalProject\n#check LocalProject.X"
    )
```

For a Mathlib checkout, `lake exe cache get` downloads its compiled artifacts.
Use a fresh Python process after changing the Lean version or rebuilding modules
that Pyle has already imported.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, builds, tests, and
release instructions.
