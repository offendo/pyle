"""Internal loader used automatically by pyle; no user import is required."""
import ctypes
import ctypes.util
import json
from pathlib import Path
import sys

_handles = []


def load(lean_version, lean_githash):
    if sys.platform != "linux":
        raise ImportError("Pyle's patched runtime currently supports Linux only")
    directory = Path(__file__).resolve().parent
    try:
        metadata = json.loads((directory / "runtime.json").read_text())
        identity = metadata["lean_version"], metadata["lean_githash"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ImportError("Pyle's patched runtime metadata is missing or invalid; reinstall pyle-lean-runtime") from error
    if identity != (lean_version, lean_githash):
        raise ImportError(
            "Pyle and its patched runtime were built for different Lean toolchains; "
            "reinstall both against the same Lean version"
        )
    library = directory / "libleanshared.so"
    # A previously loaded stock Lean would retain global state and symbol bindings.
    maps = Path("/proc/self/maps")
    if maps.exists():
        for line in maps.read_text().splitlines():
            if "libleanshared.so" in line and str(library) not in line:
                raise ImportError("Another Lean runtime is already loaded; import pyle in a fresh process")
    # Lean bundles LLVM's unwinder. GCC must be first for extension exceptions.
    gcc = ctypes.util.find_library("gcc_s")
    if gcc:
        _handles.append(ctypes.CDLL(gcc, mode=ctypes.RTLD_GLOBAL))
    try:
        handle = ctypes.CDLL(str(library), mode=ctypes.RTLD_GLOBAL)
    except OSError as error:
        raise ImportError("Could not load Pyle's installed patched runtime: " + str(error)) from error
    _handles.append(handle)
    return handle
