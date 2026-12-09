"""GMP's pre-C23 compiler probes must work with newer compiler defaults."""
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


def configure_gmp(source):
    # Exercise the actual build rule without fetching or compiling Lean.
    runtime = Path(__file__).resolve().parents[1] / 'runtime/CMakeLists.txt'
    cmake = runtime.read_text()
    rule = cmake[cmake.index('set(gmp_headers '):cmake.index('set(openssl_headers ')]
    (source / 'CMakeLists.txt').write_text(
        'cmake_minimum_required(VERSION 3.21)\n'
        'project(gmp_probe LANGUAGES NONE)\n'
        'find_program(SH_EXECUTABLE sh REQUIRED)\n'
        'set(gmp_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}")\n'
        + rule + '\nadd_custom_target(headers ALL DEPENDS "${gmp_headers}/gmp.h")\n'
    )
    build = source / 'build'
    configured = subprocess.run(
        ['cmake', '-S', str(source), '-B', str(build)], capture_output=True, text=True,
    )
    if configured.returncode:
        return configured
    return subprocess.run(
        ['cmake', '--build', str(build)], capture_output=True, text=True,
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
srcdir=$(dirname "$0")
[ "$ABI" = 64 ]
${CC:-cc} $CFLAGS -c "$srcdir/probe.c"
''')
    result = configure_gmp(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / 'build/headers/gmp/probe.o').is_file()


def test_configure_failure_surfaces_compiler_diagnostic(tmp_path):
    (tmp_path / 'configure').write_text('''
printf 'cc: fatal error: missing test header\\n' >&2
exit 1
''')
    result = configure_gmp(tmp_path)
    assert result.returncode != 0
    assert 'fatal error: missing test header' in result.stdout + result.stderr
