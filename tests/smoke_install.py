"""Run with an installed package, outside the source checkout."""
import argparse
from pathlib import Path
import os
import shutil
import sys

parser = argparse.ArgumentParser()
parser.add_argument('--runtime', choices=['stock', 'patched'])
parser.add_argument('--portable', action='store_true')
args = parser.parse_args()
if args.portable:
    # Exercise the installed wheel with no Lean/compiler commands on PATH and
    # no project or toolchain overrides. These changes affect this process only.
    for variable in ('LEAN_PATH', 'LEAN_SYSROOT', 'LD_LIBRARY_PATH', 'DYLD_LIBRARY_PATH'):
        os.environ.pop(variable, None)
    os.environ['PATH'] = str(Path(sys.executable).parent)

import pyle
import pyle_backend

pyle_backend.load()
from pyle_backend import loader as backend

if args.portable:
    from pyle_backend.toolchain import LEAN_PREFIX
    assert LEAN_PREFIX is None, LEAN_PREFIX
    assert shutil.which('lean') is None, 'Run portable tests without Lean on PATH'
    bundled = Path(pyle_backend.__file__).resolve().parent / 'lean/lib/lean'
    assert (bundled / 'Init.olean').is_file(), bundled
if args.runtime:
    assert bool(backend._runtime_handle) == (args.runtime == 'patched'), pyle.__file__
    maps = Path('/proc/self/maps')
    if maps.exists():
        paths = {line.split()[-1] for line in maps.read_text().splitlines() if 'libleanshared.so' in line}
        assert len(paths) == 1, paths
        if args.runtime == 'patched':
            assert '/_pyle_lean_runtime/' in next(iter(paths)), paths
        elif args.portable:
            assert '/pyle_backend/lean/lib/lean/' in next(iter(paths)), paths
    elif args.portable:
        handle = backend._runtime_handle if args.runtime == 'patched' else backend._stock_runtime_handle
        assert handle is not None
        expected = '/_pyle_lean_runtime/' if args.runtime == 'patched' else '/pyle_backend/lean/lib/lean/'
        assert expected in str(handle._name), handle._name

for module in ('Init', 'Lean', 'Std'):
    response, _, _ = pyle.evaluate(f'import {module}\n#eval 2 + 2')
    assert isinstance(response, dict), response
    data = response
    assert not data['error'], data
    assert not [m for m in data['messages'] if m['severity'] == 'error'], data
    assert data['messages'][-1]['data'] == '4', data

with pyle.Evaluator(n_workers=2) as lean:
    responses, durations = lean.evaluate(
        ['import Lean\n#eval 2 + 2', 'import Lean\n#eval 3 + 3'],
    )
assert len(responses) == len(durations) == 2
for response, expected in zip(responses, ('4', '6')):
    assert isinstance(response, dict), response
    data = response
    assert not data['error'], data
    assert not [m for m in data['messages'] if m['severity'] == 'error'], data
    assert data['messages'][-1]['data'] == expected, data

# Verify C++ exception unwinding with either runtime (including GCC/LLVM mixing).
try:
    pyle.evaluate([], n_workers=0)
except ValueError:
    pass
else:
    raise AssertionError('Expected invalid worker count to raise ValueError')
print('Installed Pyle evaluates Init, Lean, and Std imports successfully')
