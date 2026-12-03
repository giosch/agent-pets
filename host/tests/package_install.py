"""Install wheel builds from an sdist; verify stable hooks, queued state and artwork."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]


def main():
    with tempfile.TemporaryDirectory(prefix='agent pets package ') as temporary:
        home = Path(temporary)
        env = {**os.environ, 'AGENT_PETS_HOME': str(home/'state'),
               'CODEX_HOME': str(home/'codex'), 'CLAUDE_CONFIG_DIR': str(home/'claude')}
        env.pop('PYTHONPATH', None)

        def run(*argv, **kwargs):
            return subprocess.run(argv, cwd=home, env=env, check=True, timeout=180, **kwargs)

        run(sys.executable, '-m', 'build', '--sdist', '--no-isolation', '--outdir', temporary, str(ROOT))
        shutil.unpack_archive(next(home.glob('*.tar.gz')), home/'source')
        source, = (home/'source').iterdir()
        project = source/'pyproject.toml'
        original = project.read_text(encoding='utf-8')
        run('uv', 'venv', '--python', sys.executable, '--no-python-downloads', str(home/'venv'))
        binary = home/'venv'/('Scripts' if os.name == 'nt' else 'bin')
        python = binary/('python.exe' if os.name == 'nt' else 'python')
        app = binary/('agent-pets.exe' if os.name == 'nt' else 'agent-pets')
        profiles = {'claude': home/'claude/settings.json', 'codex': home/'codex/hooks.json'}

        def install(version):
            project.write_text(re.sub(r'(?m)^version = ".*"$', f'version = "{version}"', original), encoding='utf-8')
            output = home/version
            run(sys.executable, '-m', 'build', '--wheel', '--no-isolation', '--outdir', str(output), str(source))
            wheel, = output.glob('*.whl')
            with ZipFile(wheel) as archive:
                assert not any(n.startswith('agent_pets_daemon/') for n in archive.namelist())
                for name in ('firmware/firmware.bin', 'web_setup_assets/bundle.json'):
                    staged = ROOT/'host/agent_pets_habitat'/name
                    if staged.is_file():
                        assert archive.read('agent_pets_habitat/'+name) == staged.read_bytes()
            run('uv', 'pip', 'install', '--python', str(python), '--reinstall',
                'agent-pets-habitat[usb,bluetooth] @ '+wheel.as_uri())
            run(str(app), 'self-test')

        def send(source_name, event):
            groups = json.loads(profiles[source_name].read_bytes())['hooks'][event]
            handler, = [h for g in groups for h in g['hooks'] if h.get('statusMessage') == 'Updating Agent Pets habitat']
            if source_name == 'claude':
                argv = [handler['command'], *handler['args']]
            elif os.name == 'nt':
                argv = ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', handler['commandWindows']]
            else:
                argv = ['/bin/sh', '-c', handler['command']]
            run(*argv, input=json.dumps({'hook_event_name': event, 'session_id': 'package-check'}).encode())

        def verify(attention):
            # Hardware-free host; real installed CLI, inbox, model, hooks and artwork.
            with subprocess.Popen([str(python), str(ROOT/'host/tests/foreground_fixture.py'),
                                   'agent_pets_habitat.cli', '--state-dir', str(home/'state'),
                                   'serve', '--port', '0'], cwd=home, env=env,
                                  stdout=subprocess.PIPE, text=True) as host:
                try:
                    base = host.stdout.readline().split()[-1]
                    with urllib.request.urlopen(base+'v1/snapshot', timeout=5) as reply:
                        sessions = json.load(reply)['sessions']
                    assert {s['id']: s['attention'] for s in sessions} == {
                        'claude:package-check': attention, 'codex:package-check': attention}
                    for asset in ('art/character/clawd/editing', 'habitat.js', 'connections.js'):
                        with urllib.request.urlopen(base+asset, timeout=5) as reply:
                            assert reply.status == 200 and reply.read()
                finally:
                    if host.poll() is None: run(str(app), 'stop')
                    host.wait(timeout=15)

        install('0.0.1')  # Test-local versions; no release artifacts are published.
        run(str(app), 'install-hooks', 'both')
        before = {name: p.read_bytes() for name, p in profiles.items()}
        for name in profiles: send(name, 'UserPromptSubmit')
        verify('none')
        install('0.0.2')
        for name, p in profiles.items():
            assert p.read_bytes() == before[name]
            send(name, 'Stop')
        verify('ready')
        run(str(app), 'unregister')
        print('Sdist/wheel installation, both installed hook commands, stable upgrade and packaged artwork passed.')


if __name__ == '__main__':
    main()
