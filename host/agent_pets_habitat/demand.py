"""Gift-only durable wake arbitration. No process or device polling while dormant."""
import ctypes
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import time
import uuid

from .lifetimes import awake_time,SUBSTANTIVE
from .native_host import desktop_epoch, file_lock

LABEL='io.agentpets.gift'
MARKER='Agent Pets demand v1'


def read(path,default=None):
    try:return json.loads(path.read_text(encoding='utf-8'))
    except (OSError,ValueError):return default


def atomic(path,value):
    from .storage import atomic as replace
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    replace(path,(json.dumps(value,indent=2)+'\n').encode(),0o600)


def gate(directory):
    return file_lock(directory / 'demand.lock')


def login_epoch(require_graphics=False):
    if sys.platform!='darwin':
        return desktop_epoch()
    security=ctypes.CDLL('/System/Library/Frameworks/Security.framework/Security')
    call=security.SessionGetInfo
    call.argtypes=(ctypes.c_uint32,ctypes.POINTER(ctypes.c_uint32),ctypes.POINTER(ctypes.c_uint32))
    call.restype=ctypes.c_int32
    ident,attributes=ctypes.c_uint32(),ctypes.c_uint32()
    if call(0xffffffff,ctypes.byref(ident),ctypes.byref(attributes))!=0:
        raise RuntimeError('Could not identify the macOS login session')
    if require_graphics and not attributes.value & 0x10:return None
    system=ctypes.CDLL('/usr/lib/libSystem.B.dylib')
    sysctl=system.sysctlbyname
    sysctl.argtypes=(ctypes.c_char_p,ctypes.c_void_p,ctypes.POINTER(ctypes.c_size_t),ctypes.c_void_p,ctypes.c_size_t)
    sysctl.restype=ctypes.c_int
    buffer=ctypes.create_string_buffer(64);length=ctypes.c_size_t(64)
    if sysctl(b'kern.bootsessionuuid',buffer,ctypes.byref(length),None,0):raise RuntimeError('Could not read the Mac boot identity')
    boot=buffer.value.decode('ascii')
    if not re.fullmatch(r'[0-9A-Fa-f-]{36}',boot):raise RuntimeError('Could not identify the current Mac boot')
    return boot.upper()+':'+str(ident.value)


def config(directory):return read(directory/'demand.json',{})


def marker(directory,settings):
    generation=settings.get('generation','')
    if not re.fullmatch('[a-f0-9]{32}',generation):raise ValueError('Invalid demand generation')
    return directory/'wake'/generation/'run'


def create_demand(directory,settings):
    path=marker(directory,settings)
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    path.touch(mode=0o600,exist_ok=True)


def job(directory,root,generation):
    guard=('if [ -f "$1" ]; then exec /bin/sh "$1" "$2" "$3" "$4"; fi; '
           'mkdir -p "$2/tripped" "$2/backlog"; /bin/date +%s > "$2/tripped/$4"; '
           'if [ -f "$2/wake/$4/run" ]; then mv "$2/wake/$4/run" "$2/backlog/$4"; fi')
    return {'Label':LABEL,'ProgramArguments':['/bin/sh','-c',guard,'agent-pets',str(root/'demand-runner'),str(directory),str(root/'agent-pets'),generation],
            'QueueDirectories':[str(directory/'wake'/generation)],'ThrottleInterval':10,
            'LimitLoadToSessionType':'Aqua','StandardOutPath':str(directory/'host.log'),
            'StandardErrorPath':str(directory/'host.log')}


def register(directory,settings):
    if settings.get('backend'):
        from .native_jobs import activate as native_activate
        native_activate(settings)
        return
    domain=f'gui/{os.getuid()}'
    target=domain+'/'+LABEL
    # Idempotent under simultaneous first hooks; launchd owns job serialization.
    result=subprocess.run(['/bin/launchctl','bootstrap',domain,settings['plist']],capture_output=True,text=True,timeout=.8)
    if result.returncode:
        existing=subprocess.run(['/bin/launchctl','print',target],capture_output=True,text=True,timeout=.5)
        if existing.returncode or settings['runner'] not in existing.stdout or settings['generation'] not in existing.stdout:
            raise RuntimeError('macOS could not register Agent Pets; queued events are retained')


def activation_gate(directory,blocking=True):
    return file_lock(directory / 'activation.lock', blocking)


def activate(directory,settings,*,blocking=False):
    try:
        with activation_gate(directory,blocking=blocking):
            latest=config(directory)
            if (latest.get('generation')!=settings['generation'] or not latest.get('enabled') or
                    latest.get('paused') or latest.get('activation')!='ready'):return False
            until=time.monotonic()+(5 if blocking else 0)
            while True:
                try:register(directory,latest);break
                except (RuntimeError,subprocess.SubprocessError):
                    if time.monotonic()>=until:raise
                    time.sleep(.1)
            with gate(directory):
                latest=config(directory)
                if latest.get('generation')==settings['generation']:
                    latest['registered_epoch']=settings.get('registration_epoch')
                    latest['registered_awake']=awake_time()
                    latest['register_until']=0
                    atomic(directory/'demand.json',latest)
        (directory/'activation-error.json').unlink(missing_ok=True)
        return True
    except (OSError,RuntimeError,subprocess.SubprocessError) as error:
        atomic(directory/'activation-error.json',{'message':str(error),'time':time.time()})
        if settings.get('backend') and not isinstance(error, BlockingIOError):
            with gate(directory):
                latest=config(directory)
                if latest.get('generation')==settings['generation']:
                    latest.update(registered_epoch=None,register_until=0)
                    atomic(directory/'demand.json',latest)
        return False


def enqueue_signal(directory,signal):
    from .inbox import enqueue
    try:epoch=login_epoch(require_graphics=True)
    except (OSError,RuntimeError,subprocess.SubprocessError):epoch=None
    stamp=awake_time()
    with gate(directory):
        settings=config(directory)
        if settings.get('marker')!=MARKER or not settings.get('enabled') or settings.get('paused'):return False
        # A tripped generation stays unwatched; payloads are still durably retained.
        tripped=directory/'tripped'/settings['generation']
        cold = settings.get('backend') == 'windows' and not marker(directory,settings).exists()
        if not tripped.exists() and settings.get('activation')=='ready':create_demand(directory,settings)
        enqueue(directory,signal,{'awake':stamp,'epoch':epoch})
        settings['revision']=settings.get('revision',0)+1
        atomic(directory/'demand.json',settings)
        run=(settings.get('activation')=='ready' and not tripped.exists() and (epoch is not None or not settings.get('backend')) and
             (cold or ((epoch!=settings.get('register_epoch') or stamp>=settings.get('register_until',0)) and
             (epoch!=settings.get('registered_epoch') or stamp-settings.get('registered_awake',0)>=60))))
        if run:
            settings['register_until']=stamp+2
            settings['register_epoch']=epoch
            atomic(directory/'demand.json',settings)
    if not run and settings.get('activation') in {'repair','registering'} and signal.kind in SUBSTANTIVE:
        if settings.get('backend'):
            start_activation(directory, settings, recover=True)
            return True
        try:settings=rotate(directory,settings['generation'],nonblocking=True);run=bool(settings)
        except (OSError,RuntimeError,subprocess.SubprocessError):pass
    elif not run and settings.get('activation')=='ready' and tripped.exists() and signal.kind in SUBSTANTIVE:
        try:trip_time=float(tripped.read_text().strip())
        except (OSError,ValueError):trip_time=tripped.stat().st_mtime
        if time.time()-trip_time>=300:
            if settings.get('backend'):
                start_activation(directory, settings, recover=True)
                return True
            try:settings=rotate(directory,settings['generation'],nonblocking=True);run=bool(settings)
            except (OSError,RuntimeError,subprocess.SubprocessError):pass
    if run:
        if settings.get('backend') == 'systemd':
            start_activation(directory, settings)
        else:
            activate(directory,{**settings,'registration_epoch':epoch})
    return True


def start_activation(directory, settings, *, recover=False):
    """Keep unit reloads and generation repair outside the agent's hook timeout."""
    from .native_host import venv_python
    python = venv_python(Path(settings['runner']).parent/'releases'/settings['version'])
    cmd = [python,'-I','-m','agent_pets_habitat.cli','--state-dir',directory,
           'demand-activate',settings['generation']]
    if recover:
        cmd.append('--recover')
    with (directory/'host.log').open('ab') as log:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         start_new_session=os.name!='nt', creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))


def activate_generation(directory, generation, recover):
    settings=config(directory)
    if settings.get('generation')!=generation or not settings.get('backend'):
        return
    if recover:
        settings=rotate(directory,generation)
    epoch=login_epoch(require_graphics=True)
    if settings and epoch:
        activate(directory,{**settings,'registration_epoch':epoch},blocking=True)


def final_check(directory,revision,has_sessions,*,generation,now=None):
    """Called after normal replay; never hold this lock over device rest/close."""
    from .inbox import pending
    with gate(directory):
        settings=config(directory)
        if settings.get('generation')!=generation:return True
        if settings.get('activation')!='ready' or settings.get('paused') or not settings.get('enabled'):
            return True  # Pause/upgrade/uninstall own the wake token, not this worker.
        stamp=awake_time() if now is None else now
        if (settings.get('revision',0)!=revision or pending(directory) or has_sessions or
                settings.get('hold_epoch')==settings.get('epoch') and stamp<settings.get('hold_until',0)):
            return False
        marker(directory,settings).unlink(missing_ok=True)
        return True


def stop_ingress(directory,*,paused=False,uninstall=False):
    with gate(directory):
        settings=config(directory)
        settings.update(paused=paused,enabled=not uninstall,activation='stopping')
        atomic(directory/'demand.json',settings)
        old=marker(directory,settings)
        if old.exists():
            parked=directory/'backlog'/settings['generation']
            parked.parent.mkdir(exist_ok=True,mode=0o700)
            os.replace(old,parked)
    return settings


def bootout(settings,timeout=2):
    directory=Path(settings['directory'])
    with activation_gate(directory):_bootout(settings,timeout)


def _bootout(settings,timeout=2):
    if settings.get('backend'):
        from .native_jobs import activate as native_activate
        native_activate(settings, remove=True)
        directory = Path(settings['directory'])
        wait_for_lock(directory/('runner.'+settings['generation']+'.lock'), timeout)
        wait_for_lock(directory/'host.lock', timeout)
        return
    target=f'gui/{os.getuid()}/{LABEL}'
    until=time.monotonic()+timeout
    current=subprocess.run(['/bin/launchctl','print',target],capture_output=True,text=True,timeout=timeout)
    if not current.returncode:
        if settings['runner'] not in current.stdout:
            raise RuntimeError('A different job owns the Agent Pets label')
        subprocess.run(['/bin/launchctl','bootout',target],capture_output=True,text=True,timeout=timeout,check=True)
    import fcntl
    while True:
        remaining=until-time.monotonic()
        if remaining<=0:raise TimeoutError('The previous launchd generation is still stopping')
        stopped=subprocess.run(['/bin/launchctl','print',target],capture_output=True,text=True,timeout=remaining)
        if stopped.returncode:
            with (Path(settings['directory'])/'host.lock').open('a+b') as handle:
                try:
                    fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    fcntl.flock(handle,fcntl.LOCK_UN)
                    return
                except BlockingIOError:pass
        time.sleep(min(.05,remaining))


def wait_for_lock(path, timeout):
    until=time.monotonic()+timeout
    while True:
        try:
            with file_lock(path, blocking=False):
                return
        except BlockingIOError:
            if time.monotonic() >= until:
                raise TimeoutError('The previous companion is still stopping')
            time.sleep(.05)


def rotate(directory,expected_generation,*,allow_paused=False,nonblocking=False):
    try:
        with activation_gate(directory,blocking=not nonblocking):
            return _rotate(directory,expected_generation,allow_paused=allow_paused,timeout=.3 if nonblocking else 2)
    except BlockingIOError:return None


def _rotate(directory,expected_generation,*,allow_paused=False,timeout=2):
    from .storage import atomic as replace
    with gate(directory):
        settings=config(directory)
        if (settings.get('generation')!=expected_generation or not settings.get('enabled') or
                settings.get('paused') and not allow_paused or
                settings.get('activation') not in ({'ready','repair','registering','quiescing','stopping'} if allow_paused else {'ready','repair','registering'})):return None
        previous=dict(settings)
        settings['activation']='registering'
        atomic(directory/'demand.json',settings)
        old=marker(directory,settings)
        if old.exists():
            (directory/'backlog').mkdir(exist_ok=True,mode=0o700)
            os.replace(old,directory/'backlog'/expected_generation)
    try:_bootout(previous,timeout=timeout)
    except (OSError,RuntimeError,subprocess.SubprocessError):
        with gate(directory):
            latest=config(directory)
            if latest.get('generation')==expected_generation and latest.get('activation')=='registering':
                latest['activation']='repair';atomic(directory/'demand.json',latest)
        raise
    with gate(directory):
        settings=config(directory)
        if (settings.get('generation')!=expected_generation or settings.get('activation')!='registering' or
                not settings.get('enabled') or settings.get('paused') and not allow_paused):return None
        settings.update(generation=uuid.uuid4().hex,activation='ready',paused=False,enabled=True)
        root=Path(settings['launcher']).parent
        if not settings.get('backend'):
            settings['plist']=str(root/('activation.'+settings['generation']+'.plist'))
            replace(Path(settings['plist']),plistlib.dumps(job(directory,root,settings['generation'])),0o600)
        # Fence any old worker/runner before publishing a successor's demand.
        atomic(directory/'demand.json',settings)
        create_demand(directory,settings)
    return settings


def enrollment_verified(directory,epoch,device):
    if (device.get('state')!='connected' or device.get('transport')!='USB' or
            device.get('usb_role')!='live' or device.get('board')!='es3c35p' or
            not re.fullmatch('[A-F0-9]{12}',device.get('unit',''))):return False
    with gate(directory):
        settings=config(directory)
        if (settings.get('epoch') != epoch or settings.get('paused') or not settings.get('enabled')
                or settings.get('activation') != 'ready' or settings.get('enrolled_unit')):
            return False
        settings['enrolled_unit'] = device['unit']
        settings['revision']=settings.get('revision',0)+1
        atomic(directory/'demand.json',settings)
    return True


def confirm_first_use(directory, settings, device, events):
    from .control import integration
    since = settings.get('first_use_since')
    unit = settings.get('enrolled_unit')
    scene = device.get('acknowledged_scene', {})
    if (since is None or not unit or device.get('state') != 'connected' or
            device.get('transport') != 'USB' or device.get('unit') != unit or scene.get('unit') != unit):
        return False
    for sid in scene['sessions']:
        source = sid.partition(':')[0]
        prompt = events.get(source, {}).get('prompts', {}).get(sid)
        if (not prompt or prompt['time'] < since or prompt['sequence'] > scene['sequence']
                or integration(source, directory)['state'] != 'installed'):
            continue
        with gate(directory):
            current = config(directory)
            if (current.get('generation') != settings.get('generation') or current.get('paused')
                    or not current.get('enabled') or current.get('activation') != 'ready'
                    or current.get('first_use_since') != since or current.get('enrolled_unit') != unit):
                return False
            del current['first_use_since']
            current.update(first_live_agent=source, hold_until=0, revision=current.get('revision',0)+1)
            atomic(directory/'demand.json', current)
            (directory/'setup-complete').touch(mode=0o600)
        return True
    return False
