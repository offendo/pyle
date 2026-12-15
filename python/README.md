# Pyle

Python bindings for Lean code evaluation, with managed import caching.

```python
import pyle

with pyle.Evaluator(timeout=5000, n_workers=4) as lean:
    response, duration_ms = lean.evaluate("#eval 2 + 2")
    print(response["messages"])
```

The pure Python frontend and compiled `pyle-backend` have independent versions.
The backend must match your project's Lean toolchain and this frontend's backend
interface version. See https://github.com/offendo/pyle for build and release details.
