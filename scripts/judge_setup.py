"""Prepare an isolated local judge environment and start its loopback gateway.
No host configuration or application is installed automatically; import the generated
Power manually. Run with Python 3.11+ from an extracted release directory.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / '.aftermath-judge'


LOOPBACK_ENV = {
    'AFTERMATH_API_URL': 'http://127.0.0.1:8765',
    'AFTERMATH_DEV_SECRET': 'local-demo-token',
    'AFTERMATH_TENANT': 'local-tenant',
    'AFTERMATH_PRINCIPAL': 'local-developer',
}

LAUNCHER_SOURCE = """\"\"\"Stdio launcher for the prepared Aftermath judge MCP bridge.\"\"\"
from __future__ import annotations

from pathlib import Path
import subprocess
import sys


def main() -> int:
    if len(sys.argv) < 2 or not sys.argv[1]:
        sys.stderr.write('Expected prepared judge venv interpreter path.\\n')
        return 2
    interpreter = Path(sys.argv[1])
    if not interpreter.is_file():
        sys.stderr.write(f'Prepared judge interpreter not found: {interpreter}\\n')
        return 2
    completed = subprocess.run(
        [str(interpreter), '-m', 'kiro_aftermath.mcp_bridge', *sys.argv[2:]],
        check=False,
    )
    return completed.returncode


if __name__ == '__main__':
    raise SystemExit(main())
"""


def bare_python_command() -> str:
    """Return a bare Python executable name valid under Agent Plugins 1.0.0 §7.2.1."""
    for candidate in ('python', 'python3'):
        resolved = shutil.which(candidate)
        if not resolved:
            continue
        if os.name == 'nt' and 'WindowsApps' in Path(resolved).parts:
            continue
        return candidate
    return Path(sys.executable).name


def interpreter(work: Path) -> Path:
    return work / 'venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def local_power(root: Path, work: Path, python: Path) -> Path:
    """Produce a compliant Power source and a separate workspace fallback config."""
    target = work / 'power'
    target.mkdir(parents=True, exist_ok=True)
    for name in ('skills', 'dev.kiro'):
        shutil.copytree(root / name, target / name, dirs_exist_ok=True)
    shutil.copyfile(root / 'plugin.json', target / 'plugin.json')
    (target / 'launch_mcp.py').write_text(LAUNCHER_SOURCE, encoding='utf-8')
    python_path = str(python.absolute())

    power_cfg = json.loads((root / 'mcp.json').read_text(encoding='utf-8'))
    power_cfg['mcpServers']['aftermath'].update(
        command=bare_python_command(),
        args=['${PLUGIN_ROOT}/launch_mcp.py', python_path],
        env=dict(LOOPBACK_ENV),
    )
    (target / 'mcp.json').write_text(json.dumps(power_cfg, indent=2) + '\n', encoding='utf-8')

    # Distinct workspace MCP fallback with absolute interpreter path; never edit host config.
    direct = {
        'mcpServers': {
            'aftermath': {
                'type': 'stdio',
                'command': python_path,
                'args': ['-m', 'kiro_aftermath.mcp_bridge'],
                'env': dict(LOOPBACK_ENV),
            }
        }
    }
    (work / 'workspace-mcp.json').write_text(json.dumps(direct, indent=2) + '\n', encoding='utf-8')
    return target


def prepare() -> None:
    wheels = sorted((ROOT / 'release').glob('kiro_aftermath_reference-*.whl'))
    if len(wheels) != 1:
        raise SystemExit('Expected exactly one bundled wheel in release/. Extract the complete test build.')
    py = interpreter(WORK)
    if not py.is_file():
        venv.EnvBuilder(with_pip=True).create(WORK / 'venv')
    subprocess.run([str(py), '-m', 'pip', 'install', str(wheels[0]) + '[mcp]'], check=True)
    subprocess.run([str(py), '-m', 'pip', 'check'], check=True)
    target = local_power(ROOT, WORK, py)
    print(f'\nPower import folder: {target}\nCrew app import folder: {ROOT / "crew-app"}')
    print('Next: python scripts/judge_setup.py start (keep that terminal open).')
    print('In Kiro, import the generated Power folder. Do not also register the direct workspace MCP.')


def gateway_environment(work: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.pop('AFTERMATH_DEMO_SIGNING_SECRET', None)
    env.update(AFTERMATH_BIND='127.0.0.1', AFTERMATH_PORT='8765',
               AFTERMATH_API_URL='http://127.0.0.1:8765', AFTERMATH_DEV_SECRET='local-demo-token',
               AFTERMATH_TENANT='local-tenant', AFTERMATH_PRINCIPAL='local-developer',
               AFTERMATH_DB=str(work / 'data' / 'ledger.sqlite3'),
               AFTERMATH_MOCK_DB=str(work / 'data' / 'receiver.sqlite3'))
    return env


def start() -> None:
    py = interpreter(WORK)
    if not py.is_file() or not (WORK / 'power' / 'mcp.json').is_file():
        raise SystemExit('Run python scripts/judge_setup.py prepare first.')
    data = WORK / 'data'
    data.mkdir(parents=True, exist_ok=True)
    if (data / 'ledger.sqlite3').exists() != (data / 'receiver.sqlite3').exists():
        raise SystemExit('Only one judge database exists. Stop: preserve both stores and investigate; do not recreate evidence.')
    try:
        with socket.create_connection(('127.0.0.1', 8765), timeout=0.5):
            pass
    except OSError:
        pass
    else:
        raise SystemExit('Port 8765 is already in use. Stop the previous local gateway deliberately before starting this one.')
    print('Starting the judge gateway on loopback. Existing judge evidence is preserved.', flush=True)
    try:
        subprocess.run([str(py), '-m', 'kiro_aftermath.cli'], cwd=WORK, env=gateway_environment(WORK), check=True)
    except KeyboardInterrupt:
        print('Gateway stopped. Judge evidence retained.')


def main() -> None:
    if sys.version_info < (3, 11):
        raise SystemExit('Python 3.11 or later is required.')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'start'))
    args = parser.parse_args()
    {'prepare': prepare, 'start': start}[args.action]()


if __name__ == '__main__':
    main()
