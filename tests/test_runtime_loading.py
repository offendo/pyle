"""Installed optional runtimes must fail clearly when broken or incompatible."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from pyle_backend.toolchain import LEAN_GITHASH, LEAN_VERSION

pytestmark = pytest.mark.skipif(sys.platform not in ("linux", "darwin"), reason="Patched runtime requires Linux or macOS")


@pytest.mark.parametrize('problem, message, exception', [
    ('incompatible', 'different Lean toolchains', 'ImportError'),
    ('missing_metadata', 'runtime.json', 'FileNotFoundError'),
    ('missing_library', 'libleanshared', 'OSError'),
])
def test_broken_optional_runtime_does_not_fall_back(tmp_path, problem, message, exception):
    package = tmp_path / '_pyle_lean_runtime'
    package.mkdir()
    source = Path(__file__).resolve().parents[1] / 'runtime/_pyle_lean_runtime/__init__.py'
    shutil.copyfile(source, package / '__init__.py')
    if problem != 'missing_metadata':
        metadata = {'lean_version': LEAN_VERSION, 'lean_githash': LEAN_GITHASH}
        if problem == 'incompatible':
            metadata['lean_githash'] = 'a-different-commit'
        (package / 'runtime.json').write_text(json.dumps(metadata))
    result = subprocess.run(
        [sys.executable, '-c', 'import pyle; pyle.evaluate("#check Nat")'], cwd=tmp_path,
        env={**os.environ, 'PYTHONPATH': str(tmp_path)}, capture_output=True, text=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert exception in result.stderr and message in result.stderr, result.stderr
