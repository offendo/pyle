"""Load Lean, initialize the native extension, and expose Pyle's Python API."""

import ctypes
import ctypes.util
import sys
from importlib.util import find_spec
from pathlib import Path

from . import _toolchain


def _get_lean_root():
    """Find the directory containing Lean's standard modules (under lib/lean)."""
    if _toolchain.LEAN_PREFIX is not None:
        return _toolchain.LEAN_PREFIX
    return str(Path(__file__).resolve().parent / "lean")


def _load_patched_runtime():
    """Load the optional companion package, checking its Lean version and commit."""
    if find_spec("_pyle_lean_runtime") is None:
        return None

    from _pyle_lean_runtime import load

    # An installed but broken/incompatible runtime must fail visibly.
    return load(_toolchain.LEAN_VERSION, _toolchain.LEAN_GITHASH)


def _load_stock_runtime(lean_root):
    """Return the unwinder and stock Lean library handles, loading them if needed."""
    uses_external_lean = _toolchain.LEAN_PREFIX is not None
    if uses_external_lean and sys.platform != "darwin":
        # Development Linux builds link Lean directly; the system loader loads it.
        return None, None

    gcc_handle = None
    if sys.platform == "linux":
        # C++ exceptions need GCC's unwinder loaded before Lean's LLVM unwinder.
        gcc_library = ctypes.util.find_library("gcc_s")
        if gcc_library:
            gcc_handle = ctypes.CDLL(gcc_library, mode=ctypes.RTLD_GLOBAL)

    if _toolchain.LEAN_RUNTIME_DIR is not None:
        library_directory = Path(_toolchain.LEAN_RUNTIME_DIR)
    else:
        library_directory = Path(lean_root) / "lib/lean"

    library_name = (
        "libleanshared.dylib" if sys.platform == "darwin" else "libleanshared.so"
    )
    # GLOBAL makes Lean's symbols available when Python imports the native extension.
    runtime_handle = ctypes.CDLL(
        str(library_directory / library_name), mode=ctypes.RTLD_GLOBAL
    )
    return gcc_handle, runtime_handle


# 1. Locate the standard modules and load the selected runtime BEFORE _native.
_sysroot = _get_lean_root()
# Keep the library handles alive in module globals for as long as Pyle is imported.
_runtime_handle = _load_patched_runtime()
_gcc_handle = None
_stock_runtime_handle = None
if _runtime_handle is None:
    _gcc_handle, _stock_runtime_handle = _load_stock_runtime(_sysroot)

# 2. Initialize Lean using that module directory. This also reads LEAN_PATH.
from . import _native

_native._initialize(_sysroot)

# 3. Expose the public API implemented by the compiled extension.
from ._native import evaluate, parse_header_and_body

from .evaluator import Evaluator

__all__ = ["Evaluator", "evaluate", "parse_header_and_body"]
