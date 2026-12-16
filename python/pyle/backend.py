"""Load the native backend on first use, relying on Python's module cache."""


def get_backend():
    from pyle_backend import BACKEND_INTERFACE_VERSION

    if BACKEND_INTERFACE_VERSION != 1:
        raise ImportError(f"Pyle requires backend interface 1, got {BACKEND_INTERFACE_VERSION}")
    from pyle_backend.loader import _native
    return _native
