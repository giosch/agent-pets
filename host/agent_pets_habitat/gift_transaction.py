"""Durable compensation for an interrupted gift runtime switch."""
import base64
import json
import os
from pathlib import Path
import re
import time
import uuid
from . import demand,mac_preflight as pre
from .installation import atomic as replace

FILES={'agent-pets','current-release','demand-runner','demand-startup'}


def begin(directory,root,*,previous,old_pre,source,selected,originals,paths,backup):
    value={'marker':demand.MARKER,'previous':previous,'old_pre':old_pre,'source':str(source),
           'selected':selected,'originals':originals,'paths':paths,
           'had_wake':bool(previous and previous.get('generation') and demand.marker(directory,previous).exists()),
           'files':{name:base64.b64encode(data).decode() if data is not None else None for name,data in backup.items()}}
    demand.atomic(directory/'transaction.json',value)


def restore_hooks(directory,value):
    from .hooks import configure
    from agent_pets_daemon.session_store import write_json_atomic
    source_directory=Path(value['source'])
    for source in value['selected']:
        path=Path(value['paths'][source])
        configure(source,directory,remove=True,path=path)
        if source_directory!=directory:configure(source,source_directory,remove=True,path=path)
        current=json.loads(path.read_text(encoding='utf-8-sig'))
        for event,groups in value['originals'][source].items():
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


def recover(directory,root):
    """The caller holds installation.lock. Hooks only queue while this runs."""
    journal=directory/'transaction.json'
    if not journal.exists():return False
    value=demand.read(journal,{})
    if value.get('marker')!=demand.MARKER or set(value.get('files',{}))!=FILES:
        raise RuntimeError('Unrecognized installation transaction; it was preserved')
    current=demand.config(directory)
    if current.get('marker')==demand.MARKER and current.get('generation'):
        with demand.gate(directory):
            latest=demand.config(directory)
            latest['activation']='quiescing'
            demand.atomic(directory/'demand.json',latest)
            token=demand.marker(directory,latest)
            if token.exists():
                (directory/'backlog').mkdir(exist_ok=True,mode=0o700)
                os.replace(token,directory/'backlog'/latest['generation'])
        if current.get('runner') and current.get('directory'):demand.bootout(current,timeout=10)
    with demand.gate(directory):
        for path in (directory/'wake').glob('*/run'):
            if re.fullmatch('[a-f0-9]{32}',path.parent.name):
                (directory/'backlog').mkdir(exist_ok=True,mode=0o700)
                os.replace(path,directory/'backlog'/path.parent.name)
    for name,data in value['files'].items():
        if data is None:(root/name).unlink(missing_ok=True)
        else:replace(root/name,base64.b64decode(data,validate=True),0o600 if name=='current-release' else 0o700)
    previous=value.get('previous',{})
    installed=previous.get('marker')==demand.MARKER and bool(previous.get('version'))
    with demand.gate(directory):
        latest=demand.config(directory)
        revision=max(previous.get('revision',0),latest.get('revision',0))+1
        if installed:
            previous.update(registered_epoch=None,registered_awake=0,register_until=0,revision=revision)
            demand.atomic(directory/'demand.json',previous)
        else:
            demand.atomic(directory/'demand.json',{'marker':demand.MARKER,'enabled':False,'paused':True,
                'activation':'stopping','generation':uuid.uuid4().hex,'launcher':str(root/'agent-pets'),
                'directory':str(directory),'runner':str(root/'demand-runner'),'revision':revision})
    restore_hooks(directory,value)
    if installed and previous.get('enabled') and not previous.get('paused'):
        from .inbox import pending
        with demand.gate(directory):
            demand.marker(directory,previous).parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            if value.get('had_wake') or pending(directory):demand.create_demand(directory,previous)
        if not demand.activate(directory,previous,blocking=True):raise RuntimeError('Previous runtime restored; registration needs retry')
    if not installed and value.get('old_pre'):
        old=value['old_pre'];pre.atomic(pre.profile()/'mac-preflight.json',old)
        if pre.accepted(old,time.time()):pre.register(old);pre.wake(pre.profile())
    journal.unlink()
    return True
