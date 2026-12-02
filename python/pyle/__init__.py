"""Python interface for a Lean interpreter, with optional patched runtime."""
from importlib.util import find_spec as _find_spec

from ._toolchain import LEAN_VERSION as _lean_version, LEAN_GITHASH as _lean_githash

# Load the optional runtime before the extension's ELF dependencies are resolved.
# A broken/incompatible installed runtime is an error, not a silent stock fallback.
_runtime_handle = None
if _find_spec("_pyle_lean_runtime") is not None:
    from _pyle_lean_runtime import load as _load_runtime
    _runtime_handle = _load_runtime(_lean_version, _lean_githash)

from ._native import evaluate, evaluate_many, parse_header_and_body

__all__ = ["evaluate", "evaluate_many", "parse_header_and_body"]
