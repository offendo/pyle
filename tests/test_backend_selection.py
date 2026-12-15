"""The frontend must validate the backend before loading Lean native code."""
import subprocess
import sys
from types import SimpleNamespace

import pytest

from pyle import backend


def test_import_does_not_load_lean():
    result = subprocess.run(
        [sys.executable, '-c',
         'import sys, pyle; assert "pyle_backend" not in sys.modules; '
         'assert "pyle_backend._native" not in sys.modules'],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_missing_backend_explains_installation(monkeypatch):
    def missing(name):
        raise ModuleNotFoundError(name=name)

    monkeypatch.setattr(backend, '_backend', None)
    monkeypatch.setattr(backend, 'import_module', missing)
    with pytest.raises(ImportError, match='matching your Lean toolchain'):
        backend.get_backend()


def test_incompatible_backend_is_not_loaded(monkeypatch):
    def forbidden():
        pytest.fail('Incompatible native code must not be loaded')

    package = SimpleNamespace(BACKEND_INTERFACE_VERSION=999, load=forbidden)
    monkeypatch.setattr(backend, '_backend', None)
    monkeypatch.setattr(backend, 'import_module', lambda name: package)
    with pytest.raises(ImportError, match='backend interface 1'):
        backend.get_backend()


def test_compatible_backend_loaded_once(monkeypatch):
    calls = []
    native = object()

    def load():
        calls.append(True)
        return native

    package = SimpleNamespace(BACKEND_INTERFACE_VERSION=1, load=load)
    monkeypatch.setattr(backend, '_backend', None)
    monkeypatch.setattr(backend, 'import_module', lambda name: package)
    assert backend.get_backend() is native
    assert backend.get_backend() is native
    assert calls == [True]


def test_nested_import_errors_are_preserved(monkeypatch):
    def broken(name):
        raise ModuleNotFoundError(name='backend_internal_dependency')

    monkeypatch.setattr(backend, '_backend', None)
    monkeypatch.setattr(backend, 'import_module', broken)
    with pytest.raises(ModuleNotFoundError) as error:
        backend.get_backend()
    assert error.value.name == 'backend_internal_dependency'
