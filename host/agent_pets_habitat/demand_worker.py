"""One GUI-login worker; hardware availability never decides its lifetime."""
import os
from pathlib import Path
import signal
import sqlite3
import sys
import threading
from . import demand
from .lifetimes import Lifetimes,awake_time


def worker(directory,attempt):
    directory=directory.resolve();attempt=Path(attempt).resolve()
    settings=demand.config(directory)
    from .runtime import restore_hook_paths
    restore_hook_paths(settings)
    generation=settings.get('generation','')
    if (attempt.parent!=directory or not attempt.name.startswith('attempt.'+generation+'.') or
            settings.get('marker')!=demand.MARKER or not settings.get('enabled') or settings.get('paused')):return
    timer = None
    def deadline(seconds):
        nonlocal timer
        if sys.platform != "win32":
            signal.setitimer(signal.ITIMER_REAL, seconds)
        else:
            if timer:
                timer.cancel()
            if seconds:
                timer = threading.Timer(seconds, os._exit, args=(70,))
                timer.daemon = True
                timer.start()
    if sys.platform != "win32":
        signal.signal(signal.SIGALRM,signal.SIG_DFL)
    deadline(20)
    stop=threading.Event()
    signal.signal(signal.SIGTERM,lambda *_:stop.set())
    signal.signal(signal.SIGINT,lambda *_:stop.set())
    epoch=demand.login_epoch()
    from .cli import state_owner
    from .model import Habitat
    from .server import HabitatServer
    from .themes import Themes
    from .companion import Companion
    from .storage import atomic as replace
    normal=False
    try:
        with state_owner(directory):
            with demand.gate(directory):
                latest=demand.config(directory)
                if latest.get('generation')!=generation or latest.get('activation')!='ready':return
                latest.update(epoch=epoch,registered_epoch=epoch,registered_awake=awake_time(),register_until=0)
                if latest.get('hold_epoch') is None and latest.get('hold_until'):latest['hold_epoch']=epoch
                demand.atomic(directory/'demand.json',latest)
            habitat=Habitat(directory/'sessions.json',lifetime=Lifetimes(epoch))
            with HabitatServer(0,habitat,Themes(directory/'packs'),directory=directory) as server:
                server.background_ingress=True
                consumer_ready=threading.Event();replayed=threading.Event();consumer_stop=threading.Event()
                failures=[]
                def consume():
                    from .inbox import pending
                    no_progress=None
                    try:
                        while not consumer_stop.is_set():
                            before=habitat.checkpoint
                            try:
                                pending(directory)
                                consumer_ready.set()
                                server.drain();habitat.reconcile_lifetimes(force=False)
                                server.execution_presence.reconcile(habitat)
                                replayed.set()
                                no_progress=None
                            except (OSError,sqlite3.OperationalError) as error:
                                now=awake_time()
                                if habitat.checkpoint!=before:no_progress=None
                                elif no_progress is None:no_progress=now
                                elif now-no_progress>=10:raise RuntimeError('Inbox storage is not making progress') from error
                            consumer_stop.wait(.25)
                    except BaseException as error:failures.append(error)
                consumer=threading.Thread(target=consume,name='pet-inbox',daemon=True)
                control_thread=threading.Thread(target=server.serve_forever,name='pet-control',daemon=True)
                consumer.start();control_thread.start()
                demand.atomic(directory/'connection.json',{'port':server.server_port,'key':server.key,
                    'management':server.management,'inbox':True,'pid':os.getpid()})
                companion=None
                try:
                    from .control import control
                    if not consumer_ready.wait(15) or not control(directory,'ping'):
                        raise RuntimeError('Companion control/inbox did not become ready')
                    demand.atomic(directory/'runtime.json',{'pid':os.getpid(),'python':sys.executable,'epoch':epoch,
                        'generation':generation,'state':'active','ready':True,'awake':awake_time()})
                    replace(Path(str(attempt)+'.ready'),(str(os.getpid())+'\n').encode(),0o600)
                    deadline(0)
                    idle=None;started=awake_time();healthy=False
                    while not stop.wait(.25):
                        if failures:raise RuntimeError('The inbox consumer stopped') from failures[0]
                        if not control_thread.is_alive():normal=server.intentional_shutdown;break
                        latest=demand.config(directory)
                        if (latest.get('generation')!=generation or not latest.get('enabled') or
                                latest.get('paused') or latest.get('activation')!='ready'):
                            normal=True;break
                        if companion is None and replayed.is_set():
                            companion=server.companion=Companion(habitat,directory);companion.start()
                        if companion:companion.poll_native()
                        now=awake_time()
                        if companion and latest.get('first_use_since') is not None:
                            device = companion.snapshot()
                            if device.get('transport') == 'USB' and device.get('state') == 'connected':
                                if not latest.get('enrolled_unit'):
                                    demand.enrollment_verified(directory,epoch,device)
                                elif device.get('acknowledged_scene'):
                                    with habitat.lock:
                                        events = habitat.last_events.copy()
                                    demand.confirm_first_use(directory, latest, device, events)
                        active=bool(habitat.snapshot()['sessions'])
                        hold=latest.get('hold_epoch')==epoch and now<latest.get('hold_until',0)
                        if active or hold or not replayed.is_set():idle=None
                        elif idle is None:idle=now
                        if idle is not None and now-idle>=60:
                            with server.inbox_lock:
                                habitat.reconcile_lifetimes()
                                active=bool(habitat.snapshot()['sessions'])
                                if demand.final_check(directory,latest.get('revision',0),active,generation=generation,now=now):
                                    server.accept_drains=False;normal=True;break
                        if not healthy and replayed.is_set() and consumer.is_alive() and now-started>=120:
                            (directory/'starts'/generation).unlink(missing_ok=True);healthy=True
                finally:
                    deadline(10)
                    consumer_stop.set()
                    with server.inbox_lock:server.accept_drains=False
                    server.shutdown();control_thread.join(timeout=2);consumer.join(timeout=2)
                    if companion:companion.close(intentional=normal or stop.is_set())
                    (directory/'connection.json').unlink(missing_ok=True)
                if normal or stop.is_set():(directory/'starts'/generation).unlink(missing_ok=True)
                demand.atomic(directory/'runtime.json',{'pid':None,'epoch':epoch,'generation':generation,
                    'ready':False,'state':'dormant','awake':awake_time()})
    finally:
        deadline(0)
        Path(str(attempt)+'.ready').unlink(missing_ok=True);attempt.unlink(missing_ok=True)
