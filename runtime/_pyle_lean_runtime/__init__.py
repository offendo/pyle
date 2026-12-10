"""Internal loader used automatically by pyle; no user import is required."""
import ctypes
import ctypes.util
import json
from pathlib import Path
import sys

_handles = []


def load(lean_version, lean_githash):
    if sys.platform not in ("linux", "darwin"):
        raise ImportError("Pyle's patched runtime supports Linux and macOS only")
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
    library_name = "libleanshared.dylib" if sys.platform == "darwin" else "libleanshared.so"
    library = directory / library_name
    # A previously loaded stock Lean would retain global state and symbol bindings.
    maps = Path("/proc/self/maps")
    if maps.exists():
        for line in maps.read_text().splitlines():
            if library_name in line and str(library) not in line:
                raise ImportError("Another Lean runtime is already loaded; import pyle in a fresh process")
    if sys.platform == "darwin":
        dyld = ctypes.CDLL(None)
        dyld._dyld_image_count.restype = ctypes.c_uint32
        dyld._dyld_get_image_name.argtypes = [ctypes.c_uint32]
        dyld._dyld_get_image_name.restype = ctypes.c_char_p
        for index in range(dyld._dyld_image_count()):
            name = dyld._dyld_get_image_name(index)
            if name and Path(name.decode()).name == library_name and Path(name.decode()).resolve() != library:
                raise ImportError("Another Lean runtime is already loaded; import pyle in a fresh process")
    # Lean bundles LLVM's unwinder. GCC must be first for extension exceptions.
    gcc = ctypes.util.find_library("gcc_s") if sys.platform == "linux" else None
    if gcc:
        _handles.append(ctypes.CDLL(gcc, mode=ctypes.RTLD_GLOBAL))
    try:
        handle = ctypes.CDLL(str(library), mode=ctypes.RTLD_GLOBAL)
    except OSError as error:
        raise ImportError("Could not load Pyle's installed patched runtime: " + str(error)) from error
    _handles.append(handle)
    return handle
