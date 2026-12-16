"""Python interface for an independently versioned Pyle backend."""

from .backend import get_backend
from .evaluator import Evaluator


def evaluate(*args, **kwargs):
    """Evaluate a string or sequence; return (response, duration_ms, cache).

    Batch evaluations return lists of response dictionaries and durations in
    input order. Options are state_cache=None, timeout=0 (milliseconds),
    cache_size=5, return_info_tree=False; batches accept n_workers=1, and single
    evaluations accept persist=False. The native backend loads on first use.
    """
    return get_backend().evaluate(*args, **kwargs)


def parse_header_and_body(lean_code):
    """Return the import header and body of Lean source."""
    return get_backend().parse_header_and_body(lean_code)


__all__ = ["Evaluator", "evaluate", "parse_header_and_body"]
