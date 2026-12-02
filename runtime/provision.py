"""Provision pinned sources/headers and build a private patched Lean runtime."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parent
LEAN_VERSION = '4.34.0'
LEAN_GITHASH = '293d5d0c0c3f3dded4688b3ccd6a33939ac5102b'


def run(command, **kwargs):
    subprocess.run([str(arg) for arg in command], check=True, **kwargs)


def output(command, **kwargs):
    return subprocess.check_output([str(arg) for arg in command], text=True, **kwargs).strip()


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def fetch(name, spec, cache):
    directory = cache / (name + '-' + spec['sha256'][:16])
    if (directory / '.complete').is_file():
        return directory
    archive = cache / (name + '-' + spec['sha256'] + '.tar')
    if not archive.exists() or digest(archive) != spec['sha256']:
        print('Downloading ' + spec['url'], flush=True)
        temporary = archive.with_suffix('.download')
        try:
            with urllib.request.urlopen(spec['url'], timeout=120) as response, temporary.open('wb') as target:
                shutil.copyfileobj(response, target)
            if digest(temporary) != spec['sha256']:
                raise RuntimeError('Checksum mismatch for ' + name)
            temporary.replace(archive)
        finally:
            temporary.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as staging:
        staging = Path(staging)
        with tarfile.open(archive) as source:
            # Strip the upstream top directory. Only regular files/directories
            # are needed by these builds; do not materialize archive links.
            for member in source:
                parts = Path(member.name).parts[1:]
                subdirectory = spec.get('subdirectory')
                if subdirectory:
                    if not parts or parts[0] != subdirectory:
                        continue
                    parts = parts[1:]
                if name == 'lean' and (not parts or parts[0] != 'src'):
                    continue
                if not parts or '..' in parts or not (member.isfile() or member.isdir()):
                    continue
                target = staging.joinpath(*parts)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with source.extractfile(member) as content, target.open('wb') as dest:
                        shutil.copyfileobj(content, dest)
                    target.chmod(member.mode & 0o777)
        (staging / '.complete').touch()
        if directory.exists():
            shutil.rmtree(directory)
        shutil.move(str(staging), directory)
    return directory


@contextmanager
def lock(cache):
    cache.mkdir(parents=True, exist_ok=True)
    with (cache / '.lock').open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog='Environment: LEAN_VERSION (default 4.34.0), PYLE_LEAN_RUNTIME_DIR (output), PYLE_PATCH_CACHE (download cache), PYLE_BUILD_JOBS (default 8), PYLE_PATCH_TASKS=1 (experimental task patch). No source/header paths are required.')
    parser.parse_args()
    version = os.environ.get('LEAN_VERSION', LEAN_VERSION).split(':')[-1].removeprefix('v')
    if version != LEAN_VERSION:
        parser.error('Patches currently support Lean ' + LEAN_VERSION + ' only')
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'AMD64'):
        parser.error('The patched extra currently supports x86_64 Linux only')
    jobs = os.environ.get('PYLE_BUILD_JOBS', '8')
    tasks = os.environ.get('PYLE_PATCH_TASKS', '0')
    if not re.fullmatch('[1-9][0-9]*', jobs) or tasks not in ('0', '1'):
        parser.error('PYLE_BUILD_JOBS must be positive; PYLE_PATCH_TASKS must be 0 or 1')
    for program in ('elan', 'cmake', 'make', 'perl', 'cc', 'patch', 'ar'):
        if not shutil.which(program):
            parser.error('Missing build tool: ' + program)
    env = dict(os.environ, ELAN_TOOLCHAIN='leanprover/lean4:v' + LEAN_VERSION)
    lean = Path(output(['elan', 'which', 'lean'], env=env))
    env['PATH'] = str(lean.parent) + os.pathsep + env['PATH']
    env.pop('LEAN_SYSROOT', None)
    env.pop('LEAN_PATH', None)
    if output([lean, '--githash'], env=env) != LEAN_GITHASH:
        parser.error('The installed Lean build does not match the supported official 4.34.0 toolchain')
    # The release's C++ ABI and generated headers are tied to this compiler.
    if not re.search(r'clang version 22\.1\.4\b', output([lean.parent / 'leanc', '--version'], env=env)):
        parser.error('Expected the official Lean toolchain with Clang 22.1.4')
    destination = Path(os.environ.get('PYLE_LEAN_RUNTIME_DIR', ROOT.parent / 'build' / ('lean-runtime-' + version))).resolve()
    if ROOT == destination or ROOT in destination.parents:
        # Build output below ROOT/build is allowed for an unpacked package.
        if ROOT / 'build' not in destination.parents:
            parser.error('Runtime output must not overwrite the source package')
    cache = Path(os.environ.get('PYLE_PATCH_CACHE', Path(os.environ.get('XDG_CACHE_HOME', Path.home() / '.cache')) / 'pyle' / 'patch-inputs')).resolve()
    with lock(cache):
        specs = json.loads((ROOT / 'sources.json').read_text())
        sources = {name: fetch(name, spec, cache) for name, spec in specs.items()}
        libcxx_config = cache / 'libcxx-config-22.1.4'
        libcxx_config.mkdir(exist_ok=True)
        run(['cmake', '-DSOURCE=' + str(sources['libcxx']), '-DOUTPUT=' + str(libcxx_config), '-P', ROOT / 'configure-libcxx.cmake'])
        gmp = sources['gmp']
        if not (gmp / 'gmp.h').is_file():
            run(['sh', './configure', '--disable-shared', '--disable-assembly'], cwd=gmp)
        openssl = sources['openssl']
        if not (openssl / '.pyle-generated').exists():
            run(['perl', 'Configure', 'linux-x86_64', 'no-shared', 'no-tests'], cwd=openssl)
            run(['make', '-j' + jobs, 'build_generated'], cwd=openssl)
            (openssl / '.pyle-generated').touch()
    destination.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, ROOT / 'build_lean_runtime.py', '--source', sources['lean'], '--mimalloc-source', sources['mimalloc'], '--output', destination, '--jobs', jobs]
    for include in (libcxx_config, sources['libcxx'] / 'include', gmp, sources['libuv'] / 'include', openssl / 'include'):
        command += ['--include', include]
    if tasks == '1':
        command += ['--completed-task-fast-path']
    run(command, env=env)
    metadata = {'lean_version': LEAN_VERSION, 'lean_githash': LEAN_GITHASH,
                'patches': ['native-symbol-cache'] + (['completed-task'] if tasks == '1' else [])}
    (destination / 'runtime.json').write_text(json.dumps(metadata, indent=2) + '\n')
    # Retained for standalone/manual use; normal pyle[patched] installs don't need it.
    import shlex
    (destination / 'pyle-runtime.env').write_text('export PYLE_LEAN_RUNTIME_DIR=' + shlex.quote(str(destination)) + '\n')
    print('Patched Lean runtime: ' + str(destination), flush=True)


if __name__ == '__main__':
    main()
