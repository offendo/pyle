"""Python interface for a Lean interpreter, with optional patched runtime."""
from importlib.util import find_spec as _find_spec
from pathlib import Path as _Path
import ctypes as _ctypes
import ctypes.util as _ctypes_util
import sys as _sys

from ._toolchain import (
    LEAN_VERSION as _lean_version,
    LEAN_GITHASH as _lean_githash,
    LEAN_PREFIX as _lean_prefix,
    LEAN_RUNTIME_DIR as _lean_runtime_dir,
)

# Load the optional runtime before the extension's ELF dependencies are resolved.
# A broken/incompatible installed runtime is an error, not a silent stock fallback.
_runtime_handle = None
_stock_runtime_handle = None
_gcc_handle = None
if _find_spec("_pyle_lean_runtime") is not None:
    from _pyle_lean_runtime import load as _load_runtime
    _runtime_handle = _load_runtime(_lean_version, _lean_githash)

_sysroot = _lean_prefix or str(_Path(__file__).resolve().parent / "lean")
if _runtime_handle is None and (_lean_prefix is None or _sys.platform == "darwin"):
    if _sys.platform == "linux":
        # Keep GCC's unwinder ahead of Lean's bundled LLVM unwinder.
        _gcc = _ctypes_util.find_library("gcc_s")
        if _gcc:
            _gcc_handle = _ctypes.CDLL(_gcc, mode=_ctypes.RTLD_GLOBAL)
    _suffix = ".dylib" if _sys.platform == "darwin" else ".so"
    _directory = _Path(_lean_runtime_dir) if _lean_runtime_dir else _Path(_sysroot) / "lib/lean"
    _library = _directory / ("libleanshared" + _suffix)
    _stock_runtime_handle = _ctypes.CDLL(str(_library), mode=_ctypes.RTLD_GLOBAL)

from . import _native
_native._initialize(_sysroot)
from ._native import evaluate, evaluate_many, parse_header_and_body

__all__ = ["evaluate", "evaluate_many", "parse_header_and_body"]
