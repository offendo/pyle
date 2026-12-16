"""Frontend and backend revisions must trigger independent releases."""
import importlib.util
from pathlib import Path
import subprocess

import pytest

pytest.importorskip('tomllib')
spec = importlib.util.spec_from_file_location(
    'prepare_release', Path(__file__).resolve().parents[1] / 'scripts/release.py',
)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


@pytest.fixture
def repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / 'python').mkdir()
    (tmp_path / 'runtime').mkdir()
    (tmp_path / 'python/pyproject.toml').write_text('[project]\nversion="1.0.3"\n')
    (tmp_path / 'pyproject.toml').write_text(
        '[project]\nversion="4.34.0.1"\n'
        '[project.optional-dependencies]\npatched=["pyle-lean-runtime==4.34.0.1"]\n'
    )
    (tmp_path / 'runtime/pyproject.toml').write_text('[project]\nversion="4.34.0.1"\n')
    (tmp_path / 'lean-toolchain').write_text('leanprover/lean4:v4.34.0\n')
    subprocess.run(['git', 'init', '-q'], check=True)
    subprocess.run(['git', 'add', '.'], check=True)
    subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
                    'commit', '-qm', 'Initial versions'], check=True)
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()


def test_backend_only_revision(repository):
    path = Path('pyproject.toml')
    # A C++ fix changes the backend revision without changing the patched runtime.
    path.write_text(path.read_text().replace('version="4.34.0.1"', 'version="4.34.0.2"'))
    backend = release.plan('backend', 'push', 'refs/heads/main', repository)
    frontend = release.plan('frontend', 'push', 'refs/heads/main', repository)
    assert backend == {'build': 'true', 'publish': 'true', 'tag': 'backend-v4.34.0.2'}
    assert frontend['build'] == frontend['publish'] == 'false'


def test_frontend_only_revision(repository):
    Path('python/pyproject.toml').write_text('[project]\nversion="1.0.4"\n')
    frontend = release.plan('frontend', 'push', 'refs/heads/main', repository)
    backend = release.plan('backend', 'push', 'refs/heads/main', repository)
    assert frontend == {'build': 'true', 'publish': 'true', 'tag': 'v1.0.4'}
    assert backend['build'] == backend['publish'] == 'false'


def test_manual_builds_do_not_publish(repository):
    for component in ('frontend', 'backend'):
        result = release.plan(component, 'workflow_dispatch', 'refs/heads/main', '')
        assert result['build'] == 'true'
        assert result['publish'] == 'false'


def test_backend_tag_must_match_its_version(repository):
    with pytest.raises(ValueError, match='Tag must match'):
        release.plan('backend', 'push', 'refs/tags/backend-v4.35.0.1', '')


def test_backend_requires_matching_toolchain(repository):
    Path('lean-toolchain').write_text('leanprover/lean4:v4.35.0\n')
    with pytest.raises(ValueError, match='Lean version'):
        release.plan('backend', 'workflow_dispatch', 'refs/heads/main', '')


def test_manual_publish_retries_unchanged_version(repository):
    for component, tag in [('frontend', 'v1.0.3'), ('backend', 'backend-v4.34.0.1')]:
        assert release.plan(component, 'workflow_dispatch', 'refs/heads/main',
                            repository, manual_publish=True) == {
            'build': 'true', 'publish': 'true', 'tag': tag,
        }


def test_manual_publish_on_other_branch_does_not_publish(repository):
    result = release.plan('backend', 'workflow_dispatch', 'refs/heads/ci-tests',
                          repository, manual_publish=True)
    assert result['publish'] == 'false'


@pytest.fixture
def failed_release(repository, monkeypatch):
    tag = 'backend-v4.34.0.1'
    subprocess.run(['git', 'tag', tag], check=True)
    Path('ci-fix').write_text('workflow-only fix')
    subprocess.run(['git', 'add', '.'], check=True)
    subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
                    'commit', '-qm', 'Fix CI'], check=True)
    monkeypatch.setenv('GITHUB_REPOSITORY', 'example/pyle')
    return tag


@pytest.mark.parametrize('status', [0, 1, 403])
def test_retry_moves_only_unpublished_tag(failed_release, monkeypatch, status):
    original = subprocess.run
    calls = []

    def run(args, **kwargs):
        if args[0] != 'gh':
            return original(args, **kwargs)
        calls.append(args)
        if '--method' in args:
            return subprocess.CompletedProcess(args, 0)
        stderr = 'gh: Not Found (HTTP 404)' if status == 1 else 'gh: Forbidden (HTTP 403)'
        return subprocess.CompletedProcess(args, status, stdout='', stderr=stderr)

    monkeypatch.setattr(release.subprocess, 'run', run)
    if status == 0:
        with pytest.raises(ValueError, match='already has a release'):
            release.ensure_tag(failed_release, retry=True)
    elif status == 403:
        with pytest.raises(subprocess.CalledProcessError):
            release.ensure_tag(failed_release, retry=True)
    else:
        release.ensure_tag(failed_release, retry=True)
    mutations = [call for call in calls if '--method' in call]
    assert len(mutations) == (1 if status == 1 else 0)
    if mutations:
        assert mutations[0][mutations[0].index('--method') + 1] == 'PATCH'
        assert 'force=true' in mutations[0]
        commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
        assert f'sha={commit}' in mutations[0]
