"""Explicit Terminal maintenance, independent of the worker being replaced."""
import json
from pathlib import Path
import subprocess

from . import companion_release as releases


def run(*, check_only=False):
    from . import demand, gift_install as install, mac_preflight as pre
    settings = demand.config(install.profile())
    if settings.get('marker') != demand.MARKER or not settings.get('enabled'):
        raise RuntimeError('No companion is installed. Use the setup command at pets.giosch.com.')
    release = releases.latest()
    result = releases.check(settings['version'], release=release)
    if check_only:
        print(json.dumps(result, indent=2));return result
    if not result['available']:
        print('Agent Pets Companion is up to date (installed ' + settings['version'] + ').');return result
    # Pin this specific checked release throughout the install, even if a newer
    # one is published before setup completes. No shell or downloaded script.
    uv = pre.supported()
    requirement = 'agent-pets-habitat @ ' + release['wheel']['url'] + '#sha256=' + release['wheel']['sha256']
    subprocess.run([uv,'tool','install','--force','--python','3.14','--no-python-downloads',requirement],check=True)
    tool_dir = subprocess.run([uv,'tool','dir'],check=True,capture_output=True,text=True).stdout.strip()
    launcher = Path(tool_dir)/'agent-pets-habitat/bin/agent-pets'
    subprocess.run([str(launcher),'setup','--sha256',release['wheel']['sha256']],check=True)
    return result
