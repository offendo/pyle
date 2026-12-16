# Pyle

Python bindings for Lean code evaluation, with managed import caching.

```python
import pyle

with pyle.Evaluator(timeout=5000, n_workers=4) as lean:
    response, duration_ms = lean.evaluate("#eval 2 + 2")
    print(response["messages"])
```

Download the frontend and a backend wheel matching your Python version,
platform, and Lean toolchain from [GitHub Releases](https://github.com/offendo/pyle/releases).
Install them together with `uv pip install ./pyle-*.whl ./pyle_backend-*.whl`.

See the [user guide](https://github.com/offendo/pyle#readme) for installation,
batches, options, and Mathlib usage. Development and release instructions are in
[CONTRIBUTING.md](https://github.com/offendo/pyle/blob/main/CONTRIBUTING.md).
