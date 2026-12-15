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
