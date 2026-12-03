"""Run with an installed package, outside the source checkout."""
import argparse
import json
from pathlib import Path
import pyle

parser = argparse.ArgumentParser()
parser.add_argument('--runtime', choices=['stock', 'patched'])
args = parser.parse_args()
if args.runtime:
    assert bool(pyle._runtime_handle) == (args.runtime == 'patched'), pyle.__file__
    maps = Path('/proc/self/maps')
    if maps.exists() and args.runtime == 'patched':
        paths = {line.split()[-1] for line in maps.read_text().splitlines() if 'libleanshared.so' in line}
        assert len(paths) == 1 and '/_pyle_lean_runtime/' in next(iter(paths)), paths

for module in ('Init', 'Lean', 'Std'):
    response, _, _ = pyle.evaluate(f'import {module}\n#eval 2 + 2')
    data = json.loads(response)
    assert not data['error'], data
    assert not [m for m in data['messages'] if m['severity'] == 'error'], data
    assert data['messages'][-1]['data'] == '4', data

# Verify C++ exception unwinding with either runtime (including GCC/LLVM mixing).
try:
    pyle.evaluate_many([], n_workers=0)
except ValueError:
    pass
else:
    raise AssertionError('Expected invalid worker count to raise ValueError')
print('Installed Pyle evaluates Init, Lean, and Std imports successfully')
