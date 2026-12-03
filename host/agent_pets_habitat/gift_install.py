"""Transactional Python gift activation, preserving existing stable test paths."""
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
from contextlib import contextmanager

from . import demand,mac_preflight as pre
from .installation import atomic as replace

ROOT_MARKER='Agent Pets Python gift installation v1'


def profile():return Path.home()/'.agent-pets/gift'


def install_root():return Path.home()/'Library/Application Support/AgentPetsGift'


@contextmanager
def maintenance_lock(directory):
    import fcntl
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (directory/'installation.lock').open('a+b') as handle:
        fcntl.flock(handle,fcntl.LOCK_EX)
        try:yield
        finally:fcntl.flock(handle,fcntl.LOCK_UN)


def quiesce(directory,settings):
    from .desktop import control
    with demand.gate(directory):
        latest=demand.config(directory)
        latest['activation']='quiescing'
        demand.atomic(directory/'demand.json',latest)
    control(directory,'stop')
    demand.bootout(settings,timeout=10)
    # bootout targets only our registered job; verify its state writer is released.
    import fcntl
    until=time.monotonic()+10
    while True:
        with (directory/'host.lock').open('a+b') as handle:
            try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB);return
            except BlockingIOError:pass
        if time.monotonic()>until:raise RuntimeError('The old companion is still stopping')
        time.sleep(.1)


def install_scripts(root):
    for source,target in (('demand_runner.sh','demand-runner'),('demand_startup.sh','demand-startup')):
        replace(root/target,Path(__file__).with_name(source).read_bytes(),0o700)
    launcher=("#!/bin/sh\nset -eu\nroot="+shlex.quote(str(root))+"\n"+
              'IFS= read -r version < "$root/current-release"\n'+
              'case "$version" in ""|*[!0-9A-Za-z._-]*) exit 70;; esac\n'+
              'exec "$root/releases/$version/venv/bin/python" -m agent_pets_habitat.cli "$@"\n')
    replace(root/'agent-pets',launcher.encode(),0o700)


def verified_worker(directory,settings,timeout=20):
    from .desktop import control
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        info=control(directory,'ping')
        runtime=demand.read(directory/'runtime.json',{})
        if info and runtime.get('pid')==info['pid'] and runtime.get('generation')==settings['generation']:
            job=subprocess.run(['/bin/launchctl','print',f'gui/{os.getuid()}/{demand.LABEL}'],
                               capture_output=True,text=True,timeout=2)
            if job.returncode==0 and re.search(r'(?m)^\s*pid = '+str(info['pid'])+r'\s*$',job.stdout):return info
        time.sleep(.2)
    raise RuntimeError('The installed companion did not become ready; queued events are retained')


def setup(expected_hash=None,*,no_open=False):
    with maintenance_lock(profile()):return _setup(expected_hash,no_open=no_open)


def _setup(expected_hash=None,*,no_open=False):
    uv=pre.supported()
    directory,root=profile(),install_root()
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    previous=demand.config(directory)
    legacy=pre.profile()
    old_pre=pre.read(legacy/'mac-preflight.json',{})
    installed=previous.get('marker')==demand.MARKER and bool(previous.get('version'))
    source_directory=directory if installed or old_pre.get('marker')!=pre.MARKER else legacy
    stored=previous if installed else old_pre
    for source,variable in (('codex','CODEX_HOME'),('claude','CLAUDE_CONFIG_DIR')):
        if variable not in os.environ and source in stored.get('hook_paths',{}):
            os.environ[variable]=str(Path(stored['hook_paths'][source]).parent)
    demand.atomic(directory/'gift-setup.json',{'marker':demand.MARKER})
    from .desktop import integration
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
    launcher,version=pre.provision(root,uv,expected_hash,activate=False,owner_marker=ROOT_MARKER)
    files=('agent-pets','current-release','demand-runner','demand-startup')
    backup={name:(root/name).read_bytes() if (root/name).exists() else None for name in files}
    try:
        if installed:quiesce(directory,previous)
        elif old_pre.get('marker')==pre.MARKER:pre.stop_worker(legacy)
        if source_directory!=directory:
            import shutil
            for name in ('display.json','sessions.json','activity.sqlite3','setup-complete'):
                if (legacy/name).is_file() and not (directory/name).exists():shutil.copyfile(legacy/name,directory/name)
            if (legacy/'packs').is_dir() and not (directory/'packs').exists():shutil.copytree(legacy/'packs',directory/'packs')
        install_scripts(root)
        replace(root/'current-release',(version+'\n').encode(),0o600)
        generation=uuid.uuid4().hex
        epoch=demand.login_epoch(require_graphics=True)
        settings={**previous,'marker':demand.MARKER,'enabled':True,'paused':previous.get('paused',False),'activation':'ready',
            'generation':generation,'directory':str(directory),'launcher':str(launcher),'runner':str(root/'demand-runner'),
            'version':version,'previous_version':previous.get('version'),'epoch':epoch,
            'hold_epoch':epoch,'hold_until':demand.awake_time()+900,'hold_kind':'onboarding',
            'plist':str(root/('activation.'+generation+'.plist')),
            'hook_paths':{s:str(config_path(s)) for s in ('claude','codex')}}
        replace(Path(settings['plist']),plistlib.dumps(demand.job(directory,root,generation)),0o600)
        with demand.gate(directory):
            # Keep the old preflight disabled marker: delayed old hooks must not collect.
            if old_pre:pre.atomic(legacy/'mac-preflight.json',{**old_pre,'enabled':False,'registering':False})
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
            if source_directory!=directory:configure(source,source_directory,remove=True)
            configure(source,directory)
        if not demand.activate(directory,settings):raise RuntimeError('Could not register the installed companion')
        info=verified_worker(directory,settings) if not settings['paused'] else None
        if not no_open and info:
            subprocess.run(['/usr/bin/open','-b','com.google.Chrome',
                f"http://127.0.0.1:{info['port']}/connections#manage={info['management']}"],check=True)
            subprocess.run(['/usr/bin/open','-b','com.google.Chrome','https://pets.giosch.com/'],check=True)
        print('Agent Pets is ready. Hooks start the companion when needed; nothing starts at login.')
        print('Connect your agents in Connections. Display settings and updates use Chrome and USB.')
        return settings
    except BaseException:
        current=demand.config(directory)
        if current.get('marker')==demand.MARKER:
            try:demand.stop_ingress(directory,paused=True);demand.bootout(current,timeout=10)
            except (OSError,RuntimeError,subprocess.SubprocessError):pass
        for name,data in backup.items():
            if data is None:(root/name).unlink(missing_ok=True)
            else:replace(root/name,data,0o700 if name!='current-release' else 0o600)
        if installed:
            demand.atomic(directory/'demand.json',previous)
            if previous.get('enabled') and not previous.get('paused'):
                with demand.gate(directory):demand.create_demand(directory,previous)
                demand.activate(directory,previous)
        else:
            demand.atomic(directory/'demand.json',{'marker':demand.MARKER,'enabled':False,'paused':True,
                'activation':'stopping','generation':uuid.uuid4().hex,'launcher':str(launcher)})
            if old_pre:
                pre.atomic(legacy/'mac-preflight.json',old_pre)
                if pre.accepted(old_pre,time.time()):pre.register(old_pre);pre.wake(legacy)
        from agent_pets_daemon.session_store import write_json_atomic
        for source in selected:
            configure(source,directory,remove=True)
            if source_directory!=directory:configure(source,source_directory,remove=True)
            path=config_path(source)
            current=json.loads(path.read_text(encoding='utf-8-sig'))
            for event,groups in originals[source].items():
                target=current.setdefault('hooks',{}).setdefault(event,[])
                for saved in groups:
                    original=saved['group'];index=min(saved['index'],len(target))
                    if saved['others']:
                        matches=[g for g in target if isinstance(g,dict) and
                            {k:v for k,v in g.items() if k!='hooks'}=={k:v for k,v in original.items() if k!='hooks'} and
                            all(h in g.get('hooks',[]) for h in saved['others'])]
                        if matches:
                            found=matches[0];hooks=found['hooks'][:]
                            for position,handler in enumerate(original['hooks']):
                                if handler in saved['owned']:hooks.insert(min(position,len(hooks)),handler)
                            found['hooks']=hooks;continue
                    target.insert(index,{**original,'hooks':saved['owned']})
            write_json_atomic(path,current)
        raise


def command(action):
    if action=='status':return _command(action)
    with maintenance_lock(profile()):return _command(action)


def _command(action):
    directory=profile();settings=demand.config(directory)
    if settings.get('marker')!=demand.MARKER:raise RuntimeError('No on-demand gift companion is installed')
    pre.restore_hook_paths(settings)
    if action=='rollback':
        version=settings.get('previous_version')
        if not version or version==settings.get('version') or not re.fullmatch(r'\d+\.\d+\.\d+(?:a\d+)?',version):
            raise RuntimeError('No previous on-demand release is available')
        root=install_root();python=root/'releases'/version/'venv/bin/python'
        if not (root/'releases'/version/'verified.json').is_file():raise RuntimeError('The previous runtime is incomplete')
        subprocess.run([str(python),'-m','agent_pets_habitat.cli','self-test'],check=True)
        pointer=(root/'current-release').read_bytes()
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
                if not demand.activate(directory,updated):raise RuntimeError('Could not register the previous release')
                verified_worker(directory,updated)
        except BaseException:
            attempted=demand.config(directory)
            demand.stop_ingress(directory,paused=True)
            demand.bootout(attempted,timeout=10)
            replace(root/'current-release',pointer,0o600)
            demand.atomic(directory/'demand.json',settings)
            if settings.get('enabled') and not settings.get('paused'):
                with demand.gate(directory):demand.create_demand(directory,settings)
                demand.activate(directory,settings)
            raise
        print('Restored the previous on-demand release.');return
    if action=='status':
        from .desktop import control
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
        if not updated or not demand.activate(directory,updated):raise RuntimeError('Could not activate Agent Pets; retry the command')
        if action=='settings':pre.open_page(directory)
        return
    raise ValueError('Unknown gift command')
