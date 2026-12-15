"""Validate backend compatibility before loading any Lean native libraries."""

from importlib import import_module
from threading import RLock

BACKEND_INTERFACE_VERSION = 1
_backend = None
_lock = RLock()


def get_backend():
    global _backend
    with _lock:
        if _backend is None:
            try:
                package = import_module("pyle_backend")
            except ModuleNotFoundError as error:
                if error.name != "pyle_backend":
                    raise
                raise ImportError(
                    "Pyle requires a compiled pyle-backend matching your Lean "
                    "toolchain. Install its wheel alongside pyle."
                ) from error
            version = getattr(package, "BACKEND_INTERFACE_VERSION", None)
            if version != BACKEND_INTERFACE_VERSION:
                raise ImportError(
                    f"Pyle requires backend interface {BACKEND_INTERFACE_VERSION}; "
                    f"installed backend provides {version!r}. Install a compatible backend."
                )
            _backend = package.load()
        return _backend


class _Native:
    def __getattr__(self, name):
        return getattr(get_backend(), name)


native = _Native()
