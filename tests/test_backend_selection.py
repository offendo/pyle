"""The frontend must validate the backend before loading Lean native code."""
import subprocess
import sys
from types import ModuleType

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


def test_incompatible_backend_is_not_loaded(monkeypatch):
    package = ModuleType('pyle_backend')
    package.BACKEND_INTERFACE_VERSION = 999
    monkeypatch.setitem(sys.modules, 'pyle_backend', package)
    with pytest.raises(ImportError, match='backend interface 1'):
        backend.get_backend()
