"""Transactional companion activation with stable installed paths."""
import importlib.metadata
import json
import os
from pathlib import Path
import plistlib
import re
import shlex
import subprocess
import sys
import time
import uuid

from . import demand,runtime as pre
from .native_host import file_lock, venv_python
from .storage import atomic as replace
from .companion_release import VERSION

ROOT_MARKER='Agent Pets Python gift installation v1'


def profile():return Path.home()/'.agent-pets/gift'


def install_root():
    if os.name == 'nt':
        return Path(os.environ['LOCALAPPDATA'])/'AgentPetsGift'
    if sys.platform == 'linux':
        return Path(os.environ.get('XDG_DATA_HOME', Path.home()/'.local/share'))/'AgentPetsGift'
    return Path.home()/'Library/Application Support/AgentPetsGift'


def maintenance_lock(directory):
    return file_lock(directory/'installation.lock')


def quiesce(directory,settings):
    from .control import control
    with demand.gate(directory):
        latest=demand.config(directory)
        latest['activation']='quiescing'
        demand.atomic(directory/'demand.json',latest)
    control(directory,'stop')
    demand.bootout(settings,timeout=10)
    # bootout targets only our registered job; verify its state writer is released.
    demand.wait_for_lock(directory/'host.lock',10)


def install_scripts(root):
    if sys.platform != 'darwin':
        source = Path(__file__).with_name('native_runner.py').read_bytes()
        replace(root/'demand-runner',source,0o700)
        if os.name == 'nt':
            replace(root/'agent-pets',source,0o700)
        else:
            # Use the journalled startup path for the stdlib-only dispatcher.
            launcher = '#!/bin/sh\nexec ' + shlex.quote(sys._base_executable) + ' -I ' + shlex.quote(str(root/'demand-startup')) + ' "$@"\n'
            replace(root/'demand-startup',source,0o700)
            replace(root/'agent-pets',launcher.encode(),0o700)
        return
    for source,target in (('demand_runner.sh','demand-runner'),('demand_startup.sh','demand-startup')):
        replace(root/target,Path(__file__).with_name(source).read_bytes(),0o700)
    launcher=("#!/bin/sh\nset -eu\nroot="+shlex.quote(str(root))+"\n"+
              'IFS= read -r version < "$root/current-release"\n'+
              'case "$version" in ""|*[!0-9A-Za-z._-]*) exit 70;; esac\n'+
              'exec "$root/releases/$version/venv/bin/python" -m agent_pets_habitat.cli "$@"\n')
    replace(root/'agent-pets',launcher.encode(),0o700)


def verified_worker(directory,settings,timeout=20):
    from .control import control
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        info=control(directory,'ping')
        runtime=demand.read(directory/'runtime.json',{})
        if info and runtime.get('pid')==info['pid'] and runtime.get('generation')==settings['generation']:
            if settings.get('backend'):
                expected = venv_python(Path(settings['runner']).parent/'releases'/settings['version'])
                if Path(runtime.get('python','')) == expected and runtime.get('ready'):
                    return info
            elif sys.platform == 'darwin':
                job=subprocess.run(['/bin/launchctl','print',f'gui/{os.getuid()}/{demand.LABEL}'],
                               capture_output=True,text=True,timeout=2)
                if job.returncode==0 and re.search(r'(?m)^\s*pid = '+str(info['pid'])+r'\s*$',job.stdout):return info
        time.sleep(.2)
    raise RuntimeError('The installed companion did not become ready; queued events are retained')


def setup(expected_hash=None,*,no_open=False):
    with maintenance_lock(profile()):
        from .install_transaction import recover
        recover(profile(),install_root())
        return _setup(expected_hash,no_open=no_open)


def _setup(expected_hash=None,*,no_open=False):
    uv=pre.supported()
    directory,root=profile(),install_root()
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    previous=demand.config(directory)
    installed=previous.get('marker')==demand.MARKER and bool(previous.get('version'))
    source_directory=directory
    stored=previous
    for source,variable in (('codex','CODEX_HOME'),('claude','CLAUDE_CONFIG_DIR')):
        if variable not in os.environ and source in stored.get('hook_paths',{}):
            os.environ[variable]=str(Path(stored['hook_paths'][source]).parent)
    demand.atomic(directory/'gift-setup.json',{'marker':demand.MARKER})
    from .control import integration
    from .hooks import configure,config_path
    from .hooks import owned_hook
    from .adapters import HOOKS
    selected=[s for s in ('claude','codex') if integration(s,source_directory)['state'] in {'installed','repair'}]
    originals={}
    for source in selected:
        value=json.loads(config_path(source).read_text(encoding='utf-8-sig'))
        originals[source]={}
        for event in HOOKS[source]:
            originals[source][event]=[]
            for index,group in enumerate(value.get('hooks',{}).get(event,[])):
                if not isinstance(group,dict):continue
                owned=[h for h in group.get('hooks',[]) if owned_hook(h,source,source_directory)]
                if owned:originals[source][event].append({'index':index,'group':group,'owned':owned,
                    'others':[h for h in group.get('hooks',[]) if not owned_hook(h,source,source_directory)]})
    # Provision/self-test without changing the running release or stable launcher.
    launcher,version=pre.provision(root,uv,expected_hash,owner_marker=ROOT_MARKER)
    files=('agent-pets','current-release','demand-runner','demand-startup')
    backup={name:(root/name).read_bytes() if (root/name).exists() else None for name in files}
    from .install_transaction import begin,recover
    begin(directory,root,previous=previous,old_pre={},source=source_directory,
          selected=selected,originals=originals,paths={s:str(config_path(s)) for s in selected},backup=backup)
    try:
        if installed:quiesce(directory,previous)
        install_scripts(root)
        replace(root/'current-release',(version+'\n').encode(),0o600)
        generation=uuid.uuid4().hex
        epoch=demand.login_epoch(require_graphics=True)
        settings={**previous,'marker':demand.MARKER,'enabled':True,'paused':previous.get('paused',False),'activation':'ready',
            'generation':generation,'directory':str(directory),'launcher':str(launcher),'runner':str(root/'demand-runner'),
            'version':version,'previous_version':previous.get('previous_version') if previous.get('version')==version else previous.get('version'),'epoch':epoch,
            'hold_epoch':epoch,'hold_until':demand.awake_time()+900,'hold_kind':'onboarding',
            'plist':str(root/('activation.'+generation+'.plist')),
            'hook_paths':{s:str(config_path(s)) for s in ('claude','codex')}}
        if 'first_use_since' not in settings:
            returning = previous.get('enrolled_unit') and selected and (directory/'setup-complete').exists()
            if not returning:
                settings['first_use_since'] = time.time()
        if 'first_use_since' not in settings:
            settings['hold_kind'] = 'settings'
        if sys.platform == 'darwin':
            replace(Path(settings['plist']),plistlib.dumps(demand.job(directory,root,generation)),0o600)
        else:
            settings.pop('plist')
            settings['backend'] = 'windows' if os.name == 'nt' else 'systemd'
            base = Path(sys._base_executable)
            settings['job_python'] = str(base.with_name('pythonw.exe') if os.name == 'nt' else base)
            if os.name == 'nt':
                settings['launcher_python'] = str(base)
        with demand.gate(directory):
            latest=demand.config(directory)
            if installed:settings['paused']=latest.get('paused',settings['paused'])
            settings['revision']=max(latest.get('revision',0),settings.get('revision',0))+1
            demand.atomic(directory/'demand.json',settings)
            (directory/'wake').mkdir(exist_ok=True,mode=0o700)
            # Move only owned obsolete generation markers out of watched demand.
            for path in (directory/'wake').glob('*/run'):
                if path.is_file() and re.fullmatch('[a-f0-9]{32}',path.parent.name):
                    (directory/'backlog').mkdir(exist_ok=True,mode=0o700)
                    os.replace(path,directory/'backlog'/path.parent.name)
            demand.marker(directory,settings).parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            if not settings['paused']:demand.create_demand(directory,settings)
        for source in selected:
            configure(source,directory)
        if not settings['paused'] and not demand.activate(directory,settings,blocking=True):raise RuntimeError('Could not register the installed companion')
        info=verified_worker(directory,settings) if not settings['paused'] else None
        if not no_open and info:
            pre.open_connections(f"http://127.0.0.1:{info['port']}/connections#manage={info['management']}")
        print('Agent Pets is ready. Hooks start the companion when needed; nothing starts at login.')
        print('Connect your agents in Connections. Display settings and updates use Chrome and USB.')
        (directory/'transaction.json').unlink()
        return settings
    except BaseException:
        recover(directory,root)
        raise


def command(action):
    if action=='status':return _command(action)
    with maintenance_lock(profile()):
        from .install_transaction import recover
        recover(profile(),install_root())
        return _command(action)


def _command(action):
    directory=profile();settings=demand.config(directory)
    if settings.get('marker')!=demand.MARKER:raise RuntimeError('No Agent Pets companion is installed')
    pre.restore_hook_paths(settings)
    if action=='rollback':
        version=settings.get('previous_version')
        if not version or version==settings.get('version') or not re.fullmatch(VERSION,version):
            raise RuntimeError('No previous on-demand release is available')
        root=install_root();python=venv_python(root/'releases'/version)
        if not (root/'releases'/version/'verified.json').is_file():raise RuntimeError('The previous runtime is incomplete')
        subprocess.run([str(python),'-m','agent_pets_habitat.cli','self-test'],check=True)
        from .install_transaction import begin,recover
        files=('agent-pets','current-release','demand-runner','demand-startup')
        begin(directory,root,previous=settings,old_pre={},source=directory,selected=[],originals={},paths={},
              backup={name:(root/name).read_bytes() if (root/name).exists() else None for name in files})
        try:
            quiesce(directory,settings)
            replace(root/'current-release',(version+'\n').encode(),0o600)
            with demand.gate(directory):
                reverted=demand.config(directory)
                reverted.update(version=version,previous_version=settings['version'],activation='ready')
                demand.atomic(directory/'demand.json',reverted)
            updated=demand.rotate(directory,settings['generation'],allow_paused=True)
            if settings.get('paused'):
                demand.stop_ingress(directory,paused=True)
            elif updated:
                if not demand.activate(directory,updated,blocking=True):raise RuntimeError('Could not register the previous release')
                verified_worker(directory,updated)
        except BaseException:
            recover(directory,root)
            raise
        (directory/'transaction.json').unlink()
        print('Restored the previous on-demand release.');return
    if action=='status':
        from .control import control
        running=control(directory,'ping')
        print(json.dumps({'running':bool(running),'enabled':settings.get('enabled'),'paused':settings.get('paused'),
            'version':settings.get('version'),'runtime':demand.read(directory/'runtime.json',{}),
            'activation_error':demand.read(directory/'activation-error.json'),
            'log':str(directory/'host.log')},indent=2));return
    if action in {'pause','uninstall'}:
        demand.stop_ingress(directory,paused=action=='pause',uninstall=action=='uninstall')
        quiesce(directory,settings)
        if action=='uninstall':
            from .hooks import configure
            for source in ('claude','codex'):configure(source,directory,remove=True)
            import shutil
            root=install_root()
            if root.exists():
                if root.is_symlink() or pre.read(root/'installation.json',{}).get('marker')!=ROOT_MARKER:
                    raise RuntimeError('Unrecognized runtime root; hooks and demand are already disabled')
                shutil.rmtree(root)
        print('Agent Pets paused.' if action=='pause' else 'Agent Pets uninstalled. Preferences and bonds are retained.')
        return
    if action in {'resume','retry','settings'}:
        if not settings.get('enabled'):raise RuntimeError('Agent Pets was uninstalled; run setup again')
        if settings.get('paused') and action!='resume':raise RuntimeError('Agent Pets is paused; resume it first')
        if action=='settings':
            with demand.gate(directory):
                updated=demand.config(directory);epoch=demand.login_epoch(require_graphics=True)
                if not updated.get('enabled') or updated.get('paused'):raise RuntimeError('Agent Pets is paused or uninstalled')
                updated.update(hold_epoch=epoch,hold_until=demand.awake_time()+900,hold_kind='settings')
                updated['revision']=updated.get('revision',0)+1
                demand.atomic(directory/'demand.json',updated)
                demand.create_demand(directory,updated)
        else:updated=demand.rotate(directory,settings['generation'],allow_paused=action=='resume')
        if not updated or not demand.activate(directory,updated,blocking=True):raise RuntimeError('Could not activate Agent Pets; retry the command')
        if action=='settings':pre.open_page(directory)
        return
    raise ValueError('Unknown companion command')
