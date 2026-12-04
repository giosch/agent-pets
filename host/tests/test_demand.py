from contextlib import contextmanager
import json
import sqlite3
import threading
from unittest.mock import patch

import pytest
from agent_pets_habitat import demand,inbox
from agent_pets_habitat.adapters import Signal
from agent_pets_habitat.lifetimes import Lifetimes
from agent_pets_habitat.model import Habitat


@pytest.fixture
def profile(tmp_path,monkeypatch):
    state=tmp_path/'profile';state.mkdir()
    mutex=threading.RLock()
    @contextmanager
    def gate(_,**kwargs):
        with mutex:yield
    monkeypatch.setattr(demand,'gate',gate)
    monkeypatch.setattr(demand,'activation_gate',gate)
    monkeypatch.setattr(demand,'login_epoch',lambda **_: 'login')
    monkeypatch.setattr(demand,'awake_time',lambda:100.)
    monkeypatch.setattr(demand,'activate',lambda *_:True)
    demand.atomic(state/'demand.json',{'marker':demand.MARKER,'enabled':True,'paused':False,
        'activation':'ready','generation':'a'*32,'epoch':'login','revision':0,'launcher':str(tmp_path/'agent-pets'),
        'directory':str(state),'runner':str(tmp_path/'demand-runner')})
    return state


def test_job_uses_only_queue_demand_not_login_discovery(profile):
    value=demand.job(profile,profile.parent,'a'*32)
    assert value['QueueDirectories']==[str(profile/'wake'/('a'*32))]
    assert not {'KeepAlive','RunAtLoad','StartInterval','AbandonProcessGroup'} & value.keys()
    assert value['ThrottleInterval']==10


def test_marker_precedes_commit_and_failed_registration_keeps_events(profile,monkeypatch):
    original=inbox.enqueue
    def commit(directory,signal,ingress):
        assert demand.marker(directory,demand.config(directory)).exists()
        return original(directory,signal,ingress)
    monkeypatch.setattr(inbox,'enqueue',commit)
    monkeypatch.setattr(demand,'activate',lambda *_:False)
    assert demand.enqueue_signal(profile,Signal('codex','a','prompt'))
    assert inbox.pending(profile)
    h=Habitat(lifetime=Lifetimes('login',clock=lambda:100.))
    inbox.drain(profile,h)
    assert h.snapshot()['sessions'][0]['id']=='codex:a'


def test_concurrent_first_hooks_are_durable_and_have_one_wake_token(profile):
    threads=[threading.Thread(target=demand.enqueue_signal,args=(profile,Signal('codex',str(i),'open'))) for i in range(12)]
    for thread in threads:thread.start()
    for thread in threads:thread.join()
    assert len(list((profile/'wake').iterdir()))==1
    h=Habitat(lifetime=Lifetimes('login',clock=lambda:100.))
    inbox.drain(profile,h)
    assert len(h.sessions)==12


def test_hook_after_final_check_recreates_demand_and_is_replayed_once(profile):
    settings=demand.config(profile);demand.create_demand(profile,settings)
    assert demand.final_check(profile,0,False,generation='a'*32,now=100)
    assert not demand.marker(profile,demand.config(profile)).exists()
    # Old worker is now sending rest/closing handles. Its successor owns this event.
    demand.enqueue_signal(profile,Signal('codex','new','prompt'))
    assert demand.marker(profile,demand.config(profile)).exists()
    h=Habitat(lifetime=Lifetimes('login',clock=lambda:100.))
    inbox.drain(profile,h);inbox.drain(profile,h)
    assert len(h.sessions)==1 and h.sequence==1
    assert demand.marker(profile,demand.config(profile)).exists()


def test_arrival_before_final_check_prevents_exit_even_if_another_drain_consumed_it(profile):
    demand.enqueue_signal(profile,Signal('codex','a','prompt'))
    h=Habitat(lifetime=Lifetimes('login',clock=lambda:100.));inbox.drain(profile,h)
    assert not demand.final_check(profile,0,False,generation='a'*32,now=100)


def test_old_generation_never_clears_successor_token(profile):
    settings=demand.config(profile);settings['generation']='b'*32
    demand.atomic(profile/'demand.json',settings);demand.create_demand(profile,settings)
    assert demand.final_check(profile,0,False,generation='a'*32,now=100)
    assert demand.marker(profile,settings).exists()


def test_pause_and_uninstall_gate_late_hooks_before_sqlite(profile):
    demand.stop_ingress(profile,paused=True)
    assert not demand.enqueue_signal(profile,Signal('codex','late','prompt'))
    assert not (profile/'activity.sqlite3').exists()
    demand.stop_ingress(profile,uninstall=True)
    assert not demand.enqueue_signal(profile,Signal('codex','later','prompt'))
    assert not (profile/'activity.sqlite3').exists()


def test_quiescing_upgrade_accepts_ingress_without_activation(profile):
    settings=demand.config(profile);settings['activation']='quiescing';demand.atomic(profile/'demand.json',settings)
    with patch.object(demand,'activate') as activated:
        assert demand.enqueue_signal(profile,Signal('codex','a','prompt'))
        activated.assert_not_called()
    assert inbox.pending(profile)


def test_circuit_keeps_backlog_but_does_not_recreate_watched_token(profile):
    trip=profile/'tripped'/('a'*32);trip.parent.mkdir();trip.touch()
    assert demand.enqueue_signal(profile,Signal('codex','a','prompt'))
    assert inbox.pending(profile)
    assert not (profile/'wake').exists()


def test_old_sqlite_schema_and_checkpoint_before_delete_crash(profile):
    with sqlite3.connect(profile/'activity.sqlite3') as db:
        db.execute('CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT,observed REAL,payload TEXT)')
    demand.enqueue_signal(profile,Signal('codex','a','prompt'))
    h=Habitat(profile/'sessions.json',lifetime=Lifetimes('login',clock=lambda:100.))
    # Simulate crash after checkpoint commit but before durable inbox deletion.
    with sqlite3.connect(profile/'activity.sqlite3') as db:
        generation=db.execute('SELECT generation FROM identity').fetchone()[0]
        number,observed,payload,awake,epoch=db.execute('SELECT * FROM events').fetchone()
    h.apply(Signal(**json.loads(payload)),(generation,number),observed,ingress={'awake':awake,'epoch':epoch})
    restarted=Habitat(h.path,lifetime=h.lifetime)
    inbox.drain(profile,restarted)
    assert restarted.sequence==1 and not inbox.pending(profile)


def test_first_use_requires_fresh_visible_prompt_on_enrolled_usb(profile):
    settings=demand.config(profile);settings.update(hold_epoch='login',hold_until=1000,first_use_since=90)
    demand.atomic(profile/'demand.json',settings)
    info={'state':'connected','transport':'USB','usb_role':'web','board':'es3c35p','unit':'ECD61B3B2B88'}
    assert not demand.enrollment_verified(profile,'login',info)
    assert not demand.enrollment_verified(profile,'other',{**info,'usb_role':'live'})
    assert demand.enrollment_verified(profile,'login',{**info,'usb_role':'live'})
    assert demand.config(profile)['enrolled_unit']=='ECD61B3B2B88'
    enrolled = demand.config(profile)
    assert enrolled['hold_until'] == 1000
    assert not (profile/'setup-complete').exists()
    habitat = Habitat(profile/'sessions.json')
    scene = {'unit':info['unit'], 'sequence':1, 'sessions':['codex:a']}
    device = {**info, 'usb_role':'live', 'acknowledged_scene':scene}
    prompt = Signal('codex','a','prompt',event='UserPromptSubmit')
    with patch('agent_pets_habitat.control.integration', return_value={'state':'installed'}):
        habitat.apply(prompt,observed=80)
        assert not demand.confirm_first_use(profile,enrolled,device,habitat.last_events)
        habitat.apply(prompt,observed=100)
        assert not demand.confirm_first_use(profile,enrolled,device,habitat.last_events)
        scene['sequence'] = habitat.sequence
        scene['sessions'] = ['codex:hidden']
        assert not demand.confirm_first_use(profile,enrolled,device,habitat.last_events)
        scene['sessions'] = ['codex:a']
        assert not demand.confirm_first_use(profile,enrolled,{**device,'unit':'AAAAAAAAAAAA'},habitat.last_events)
        restored = Habitat(habitat.path)
        with patch('agent_pets_habitat.control.integration', return_value={'state':'available'}):
            assert not demand.confirm_first_use(profile,enrolled,device,restored.last_events)
        assert demand.confirm_first_use(profile,enrolled,device,restored.last_events)
    assert demand.config(profile)['hold_until'] == 0
    assert demand.config(profile)['first_live_agent'] == 'codex'
    assert (profile/'setup-complete').exists()


def test_connections_stop_can_be_explicitly_resumed(profile,monkeypatch):
    monkeypatch.setattr(demand,'_bootout',lambda *_,**__:None)
    demand.stop_ingress(profile,paused=True)
    settings=demand.config(profile)
    assert demand.rotate(profile,settings['generation']) is None
    updated=demand.rotate(profile,settings['generation'],allow_paused=True)
    assert updated and not updated['paused'] and demand.marker(profile,updated).exists()


def test_pause_during_repair_is_never_undone(profile,monkeypatch):
    monkeypatch.setattr(demand,'_bootout',lambda *_,**__:demand.stop_ingress(profile,paused=True))
    assert demand.rotate(profile,'a'*32) is None
    assert demand.config(profile)['paused']


def test_previous_login_registration_lease_cannot_suppress_first_hook(profile,monkeypatch):
    settings=demand.config(profile);settings.update(register_epoch='old-boot',register_until=10**12)
    demand.atomic(profile/'demand.json',settings)
    with patch.object(demand,'activate',return_value=True) as activate:
        assert demand.enqueue_signal(profile,Signal('codex','a','prompt'))
        activate.assert_called_once()


def test_interrupted_generation_rotation_can_be_repaired(profile,monkeypatch):
    monkeypatch.setattr(demand,'_bootout',lambda *_,**__:None)
    settings=demand.config(profile);settings['activation']='registering'
    demand.atomic(profile/'demand.json',settings)
    updated=demand.rotate(profile,'a'*32)
    assert updated['activation']=='ready' and updated['generation']!='a'*32


def test_absent_launchd_label_still_waits_for_previous_worker_lock(profile,monkeypatch):
    fcntl=pytest.importorskip('fcntl')
    from types import SimpleNamespace
    waited=[]
    with (profile/'host.lock').open('a+b') as old_worker:
        fcntl.flock(old_worker,fcntl.LOCK_EX)
        def absent(arguments,**kwargs):
            assert arguments[1]=='print'  # No job left to boot out.
            return SimpleNamespace(returncode=113,stdout='')
        def teardown(_):
            waited.append(True)
            fcntl.flock(old_worker,fcntl.LOCK_UN)
        monkeypatch.setattr(demand.subprocess,'run',absent)
        monkeypatch.setattr(demand.time,'sleep',teardown)
        demand._bootout(demand.config(profile))
    assert waited==[True]
