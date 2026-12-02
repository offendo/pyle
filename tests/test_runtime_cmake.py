"""GMP's pre-C23 compiler probes must work with newer compiler defaults."""
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


def configure_gmp(source):
    script = Path(__file__).resolve().parents[1] / 'runtime/cmake/ConfigureGmp.cmake'
    return subprocess.run(
        ['cmake', '-DSOURCE=' + str(source), '-DBINARY=' + str(source), '-P', str(script)],
        capture_output=True, text=True,
    )


pytestmark = pytest.mark.skipif(not shutil.which('cmake'), reason='CMake required')


@pytest.mark.skipif(sys.platform != 'linux' or not shutil.which('cc'), reason='Linux C compiler required')
def test_gmp_legacy_probe_with_c23_flags(tmp_path, monkeypatch):
    # Same old-style declaration and extra arguments as GMP's failing probe.
    (tmp_path / 'probe.c').write_text('''
#ifndef PYLE_TEST_FLAG
#error Existing CFLAGS were lost
#endif
void g() {}
void f() { g(1); }
''')
    monkeypatch.setenv('CFLAGS', '-O2 -std=gnu2x -DPYLE_TEST_FLAG')
    # Verify that this compiler implements the C23 behavior that breaks GMP.
    failed = subprocess.run(['cc', '-std=gnu2x', '-DPYLE_TEST_FLAG', '-c', 'probe.c'], cwd=tmp_path, capture_output=True)
    if failed.returncode == 0:
        pytest.skip('Compiler does not enforce C23 function declarations')
    (tmp_path / 'configure').write_text('''
set -eu
[ "$ABI" = 64 ]
${CC:-cc} $CFLAGS -c probe.c
''')
    result = configure_gmp(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / 'probe.o').is_file()


def test_configure_failure_surfaces_compiler_diagnostic(tmp_path):
    (tmp_path / 'configure').write_text('''
printf 'cc: fatal error: missing test header\\n## Cache variables.\\nPRIVATE_TEST_VALUE=hidden\\n' > config.log
exit 1
''')
    result = configure_gmp(tmp_path)
    assert result.returncode != 0
    assert 'fatal error: missing test header' in result.stderr
    assert 'PRIVATE_TEST_VALUE' not in result.stderr
