"""A Python wrapper that owns evaluation options and cached imports."""

from __future__ import annotations

from threading import RLock
from typing import Any, overload

from .backend import get_backend

Response = dict[str, Any]


class Evaluator:
    """Evaluate independent Lean sources with reusable imported environments.

    Defaults can be overridden per call. Timeout is in milliseconds (0 disables
    it); n_workers applies to batches. Declarations from source bodies are not
    retained between calls. Each instance serializes calls to protect its cache;
    batch evaluations can still run in parallel inside the native backend.
    """

    def __init__(
        self,
        *,
        timeout: int = 0,
        n_workers: int = 1,
        cache_size: int = 5,
        return_info_tree: bool = False,
    ):
        if timeout < 0:
            raise ValueError("timeout must be nonnegative")
        if n_workers < 1:
            raise ValueError("n_workers must be positive")
        if cache_size < 1:
            raise ValueError("cache_size must be positive")
        self._options = dict(
            timeout=timeout,
            n_workers=n_workers,
            cache_size=cache_size,
            return_info_tree=return_info_tree,
        )
        self._cache = {}
        self._lock = RLock()
        self._closed = False

    @overload
    def evaluate(
        self,
        lean_code: str,
        *,
        timeout: int | None = None,
        n_workers: int | None = None,
        return_info_tree: bool | None = None,
    ) -> tuple[Response, int]: ...

    @overload
    def evaluate(
        self,
        lean_code: list[str],
        *,
        timeout: int | None = None,
        n_workers: int | None = None,
        return_info_tree: bool | None = None,
    ) -> tuple[list[Response], list[int]]: ...

    def evaluate(
        self,
        lean_code: str | list[str],
        *,
        timeout: int | None = None,
        n_workers: int | None = None,
        return_info_tree: bool | None = None,
    ) -> tuple[Response, int] | tuple[list[Response], list[int]]:
        """Return (response, duration_ms), or lists of each in input order."""
        with self._lock:
            self._ensure_open()
            options = self._options.copy()
            if timeout is not None:
                options["timeout"] = timeout
            if n_workers is not None:
                options["n_workers"] = n_workers
            if return_info_tree is not None:
                options["return_info_tree"] = return_info_tree
            if options["timeout"] < 0:
                raise ValueError("timeout must be nonnegative")
            if options["n_workers"] < 1:
                raise ValueError("n_workers must be positive")
            if isinstance(lean_code, str):
                options.pop("n_workers")
            response, duration, cache = get_backend().evaluate(
                lean_code,
                state_cache=self._cache,
                **options,
            )
            self._cache = cache
            return response, duration

    def clear_cache(self) -> None:
        """Release this evaluator's cached imports. The evaluator stays usable."""
        with self._lock:
            self._ensure_open()
            self._cache.clear()

    def close(self) -> None:
        """Release cached imports and prevent further use. Safe to call twice.

        This does not unload the process-wide Lean runtime.
        """
        with self._lock:
            self._cache.clear()
            self._closed = True

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("Evaluator is closed")

    def __enter__(self) -> "Evaluator":
        with self._lock:
            self._ensure_open()
            return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
