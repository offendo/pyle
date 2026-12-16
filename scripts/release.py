"""Plan component releases, including explicit retries of unpublished versions."""
import argparse
import os
from pathlib import Path
import subprocess
import tomllib


COMPONENTS = {
    'frontend': ('python/pyproject.toml', 'v'),
    'backend': ('pyproject.toml', 'backend-v'),
}


def project(path):
    return tomllib.loads(Path(path).read_text())['project']


def validate_backend():
    backend = project('pyproject.toml')
    lean = Path('lean-toolchain').read_text().strip().split(':v')[-1]
    if not backend['version'].startswith(lean + '.'):
        raise ValueError('Backend version must be <Lean version>.<backend revision>')
    runtime = project('runtime/pyproject.toml')
    if backend['optional-dependencies']['patched'] != [f"pyle-lean-runtime=={runtime['version']}"]:
        raise ValueError('Backend patched extra must match the runtime package version')


def plan(component, event, ref, before, manual_publish=False):
    path, prefix = COMPONENTS[component]
    version = project(path)['version']
    tag = prefix + version
    build = True
    publish = (event == 'push' and (ref == 'refs/heads/main' or ref.startswith('refs/tags/'))) or (
        event == 'workflow_dispatch' and manual_publish and ref == 'refs/heads/main'
    )
    if event == 'push' and publish and ref.startswith('refs/heads/'):
        previous = None
        if before and set(before) != {'0'}:
            subprocess.run(['git', 'cat-file', '-e', before], check=True)
            result = subprocess.run(['git', 'show', f'{before}:{path}'], capture_output=True, text=True)
            if result.returncode == 0:
                previous = tomllib.loads(result.stdout)['project']['version']
        build = publish = version != previous
    elif publish and ref.startswith('refs/tags/') and ref != f'refs/tags/{tag}':
        raise ValueError(f'Tag must match the {component} version: {tag}')
    if build and component == 'backend':
        validate_backend()
    return {'build': str(build).lower(), 'publish': str(publish).lower(), 'tag': tag}


def ensure_tag(tag, retry=False):
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    existing = subprocess.run(['git', 'rev-parse', '--verify', f'refs/tags/{tag}^{{commit}}'],
                              capture_output=True, text=True)
    if existing.returncode == 0:
        if existing.stdout.strip() == commit:
            return
        if not retry:
            raise ValueError(f'{tag} exists on another commit; retry the unpublished release manually')
        # A failed build may have left a tag. Published releases stay immutable.
        published = subprocess.run(
            ['gh', 'api', f"repos/{os.environ['GITHUB_REPOSITORY']}/releases/tags/{tag}"],
            capture_output=True, text=True,
        )
        if published.returncode == 0:
            raise ValueError(f'{tag} already has a release; its tag cannot be moved')
        if '(HTTP 404)' not in published.stderr:
            published.check_returncode()
        subprocess.run(['gh', 'api', '--method', 'PATCH',
                        f"repos/{os.environ['GITHUB_REPOSITORY']}/git/refs/tags/{tag}",
                        '-f', f'sha={commit}', '-F', 'force=true'],
                       check=True, stdout=subprocess.DEVNULL)
        return
    subprocess.run(['gh', 'api', '--method', 'POST',
                    f"repos/{os.environ['GITHUB_REPOSITORY']}/git/refs",
                    '-f', f'ref=refs/tags/{tag}', '-f', f'sha={commit}'],
                   check=True, stdout=subprocess.DEVNULL)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('component', choices=COMPONENTS)
    args = parser.parse_args()
    ref = os.environ['GITHUB_REF']
    result = plan(args.component, os.environ['GITHUB_EVENT_NAME'], ref,
                  os.environ.get('PREVIOUS_SHA', ''),
                  manual_publish=os.environ.get('MANUAL_PUBLISH') == 'true')
    if result['publish'] == 'true' and ref.startswith('refs/heads/'):
        ensure_tag(result['tag'], retry=os.environ['GITHUB_EVENT_NAME'] == 'workflow_dispatch')
    print(result)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        for key, value in result.items():
            print(f'{key}={value}', file=output)


if __name__ == '__main__':
    main()
