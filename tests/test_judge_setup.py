"""Local Power packaging and isolation checks; not real IDE activation."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('judge_setup', ROOT / 'scripts/judge_setup.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


def test_generated_power_uses_compliant_launcher_and_distinct_workspace_fallback(tmp_path):
    work = tmp_path / 'judge workspace with spaces'
    python_with_spaces = tmp_path / 'venv with spaces' / 'Scripts' / 'python.exe'
    target = setup.local_power(ROOT, work, python_with_spaces)
    cfg = json.loads((target / 'mcp.json').read_text())['mcpServers']['aftermath']
    fallback = json.loads((work / 'workspace-mcp.json').read_text())['mcpServers']['aftermath']

    assert cfg['type'] == 'stdio'
    assert not Path(cfg['command']).is_absolute()
    assert '/' not in cfg['command'] and '\\' not in cfg['command']
    assert '..' not in cfg['command'] and '${' not in cfg['command']
    assert cfg['args'] == ['${PLUGIN_ROOT}/launch_mcp.py', str(python_with_spaces.absolute())]
    assert cfg['env']['AFTERMATH_API_URL'] == 'http://127.0.0.1:8765'
    assert (target / 'launch_mcp.py').is_file()
    assert (target / 'dev.kiro/INSTRUCTIONS.md').is_file()
    assert (target / 'dev.kiro/steering/recovery-boundaries.md').is_file()
    assert (target / 'skills/reconcile-external-effects/SKILL.md').is_file()
    assert not (target / '.kiro/settings/mcp.json').exists()

    assert fallback['type'] == 'stdio'
    assert Path(fallback['command']).is_absolute()
    assert fallback['command'] == str(python_with_spaces.absolute())
    assert fallback['args'] == ['-m', 'kiro_aftermath.mcp_bridge']
    assert fallback['env'] == cfg['env']
    assert fallback != cfg


def test_judge_gateway_environment_overrides_inherited_settings(tmp_path, monkeypatch):
    monkeypatch.setenv('AFTERMATH_BIND', '0.0.0.0')
    monkeypatch.setenv('AFTERMATH_DB', 'original-ledger')
    monkeypatch.setenv('AFTERMATH_MOCK_DB', 'original-receiver')
    monkeypatch.setenv('AFTERMATH_DEMO_SIGNING_SECRET', 'old-secret')
    env = setup.gateway_environment(tmp_path)
    assert env['AFTERMATH_BIND'] == '127.0.0.1'
    assert env['AFTERMATH_DB'] == str(tmp_path / 'data/ledger.sqlite3')
    assert env['AFTERMATH_MOCK_DB'] == str(tmp_path / 'data/receiver.sqlite3')
    assert 'AFTERMATH_DEMO_SIGNING_SECRET' not in env
    assert not (tmp_path / 'data').exists()


def test_venv_executable_path_does_not_resolve_away_the_venv(tmp_path):
    import pytest
    python = tmp_path / 'venv' / 'bin' / 'python'
    python.parent.mkdir(parents=True)
    try:
        python.symlink_to(sys.executable)
    except (OSError, NotImplementedError):
        pytest.skip('Executable symlink not supported by this host')
    target = setup.local_power(ROOT, tmp_path / 'work', python)
    power_cfg = json.loads((target / 'mcp.json').read_text())['mcpServers']['aftermath']
    fallback_cfg = json.loads((tmp_path / 'work/workspace-mcp.json').read_text())['mcpServers']['aftermath']
    assert not Path(power_cfg['command']).is_absolute()
    assert power_cfg['args'] == ['${PLUGIN_ROOT}/launch_mcp.py', str(python.absolute())]
    assert fallback_cfg['command'] == str(python.absolute())


def test_power_launcher_forwards_stdio_and_handles_spaces(tmp_path):
    work = tmp_path / 'power with spaces'
    fake_pkg_root = tmp_path / 'pkg root' / 'kiro_aftermath'
    fake_pkg_root.mkdir(parents=True)
    (fake_pkg_root / '__init__.py').write_text('', encoding='utf-8')
    (fake_pkg_root / 'mcp_bridge.py').write_text(
        'import sys\n'
        'data = sys.stdin.read()\n'
        'sys.stdout.write(f"ECHO:{sys.executable}:{data}")\n'
        'sys.stdout.flush()\n',
        encoding='utf-8',
    )
    target = setup.local_power(ROOT, work, Path(sys.executable))
    env = os.environ.copy()
    env['PYTHONPATH'] = str(fake_pkg_root.parent)
    proc = subprocess.run(
        [sys.executable, str(target / 'launch_mcp.py'), str(Path(sys.executable).absolute())],
        input='ping-stdio',
        text=True,
        capture_output=True,
        cwd=tmp_path,
        env=env,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stderr == ''
    assert proc.stdout == f'ECHO:{sys.executable}:ping-stdio'
