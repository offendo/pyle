"""Versioned native backend. Importing this module does not initialize Lean."""

BACKEND_INTERFACE_VERSION = 1


def load():
    """Load the matching runtime and initialize the native evaluator once."""
    from . import loader
    return loader._native
