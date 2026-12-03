import json
from dataclasses import fields
from unittest.mock import patch

import pytest
from agent_pets_habitat.adapters import Signal
from agent_pets_habitat.lifetimes import Lifetimes
from agent_pets_habitat.model import Habitat,Session


@pytest.fixture
def world(tmp_path):
    now=[100.]
    owners={}
    life=Lifetimes('login-one',clock=lambda:now[0],probe=lambda pid,start:owners.get((pid,start),('unknown',False)),ready=5,working=60)
    habitat=Habitat(tmp_path/'sessions.json',lifetime=life)
    def event(sid,kind,**kwargs):
        habitat.apply(Signal('codex',sid,kind,**kwargs),observed=1000,
                      ingress={'epoch':life.epoch,'awake':now[0]})
    return habitat,event,now,owners,life


def visible(h):return [s['id'] for s in h.snapshot()['sessions']]


def test_own_evidence_only_and_shared_process_does_not_pin(world):
    h,event,now,owners,life=world
    owners[10,'start']=('alive',True)
    event('a','open',owner_pid=10,owner_start='start')
    now[0]+=3
    event('b','open',owner_pid=10,owner_start='start')
    now[0]+=3
    event('b','observe')
    assert visible(h)==['codex:b']
    assert h.sessions['codex:a'].order==0
    # Removing B cannot turn the once-shared A owner into a dedicated proof.
    event('b','close');h.reconcile_lifetimes()
    assert visible(h)==[]
    event('a','prompt',owner_pid=10,owner_start='start')
    assert visible(h)==['codex:a']
    now[0]+=61;h.reconcile_lifetimes()
    assert visible(h)==[]


def test_parked_wait_survives_and_late_completion_restores_same_identity(world):
    h,event,now,owners,life=world
    event('a','prompt',turn='turn')
    event('a','approval',turn='turn',ref='call')
    order=h.sessions['codex:a'].order
    now[0]+=59;event('b','prompt')
    assert 'codex:a' in visible(h)
    now[0]+=2;event('b','tool',ref='b')
    assert visible(h)==['codex:b']
    assert h.sessions['codex:a'].waits=={'call':'approval'}
    event('a','tool_error',turn='turn',ref='call')
    assert h.sessions['codex:a'].order==order
    assert 'codex:a' in visible(h)
    assert h.sessions['codex:a'].attention!='ready'


def test_dedicated_exact_owner_pins_but_pid_reuse_releases(world):
    h,event,now,owners,life=world
    owners[10,'one']=('alive',True)
    event('a','open',owner_pid=10,owner_start='one')
    now[0]+=10000;h.reconcile_lifetimes()
    assert visible(h)==['codex:a']
    owners[10,'one']=('gone',False)
    h.reconcile_lifetimes()
    assert not h.sessions and 'codex:a' in h.closed


def test_unknown_owner_is_not_verified_exit_or_indefinite_liveness(world):
    h,event,now,owners,life=world
    event('a','open',owner_pid=99,owner_start='unknown')
    now[0]+=6;h.reconcile_lifetimes()
    assert not visible(h) and 'codex:a' in h.sessions


def test_wall_clock_and_sleep_do_not_consume_awake_budget(world):
    h,event,now,owners,life=world
    event('a','open')
    with patch('agent_pets_habitat.model.time.time',return_value=10**12):
        h.reconcile_lifetimes()
    assert visible(h)==['codex:a']
    now[0]+=5;h.reconcile_lifetimes()
    assert not visible(h)


def test_new_login_parks_before_first_subscription_and_stale_ingress_cannot_restore(world):
    h,event,now,owners,life=world
    event('a','prompt');event('a','approval',ref='wait')
    other=Lifetimes('new-login',clock=life.clock,probe=life.probe,ready=5,working=60)
    resumed=Habitat(h.path,lifetime=other)
    assert resumed.subscribe().get_nowait()['sessions']==[]
    resumed.apply(Signal('codex','a','tool',ref='old'),observed=1000,
                  ingress={'epoch':'login-one','awake':now[0]})
    assert not visible(resumed)
    assert resumed.sessions['codex:a'].waits=={'wait':'approval'}


def test_current_epoch_crash_restart_preserves_remaining_budget(world):
    h,event,now,owners,life=world
    event('a','open');now[0]+=4
    resumed=Habitat(h.path,lifetime=life)
    assert visible(resumed)==['codex:a']
    now[0]+=1;resumed.reconcile_lifetimes()
    assert not visible(resumed)


def test_legacy_reader_and_writer_rollback_remain_compatible(world):
    h,event,now,owners,life=world
    event('a','prompt');event('a','approval',ref='pending')
    data=json.loads(h.path.read_text())
    for row in data['sessions']:Session(**row)
    assert all(set(row)<={f.name for f in fields(Session)} for row in data['sessions'])
    legacy=Habitat(h.path)
    legacy.apply(Signal('codex','a','observe'),observed=1001)
    assert 'liveness' not in json.loads(h.path.read_text())
    resumed=Habitat(h.path,lifetime=life)
    assert not visible(resumed)
    assert resumed.sessions['codex:a'].waits=={'pending':'approval'}


def test_failed_commit_never_advances_liveness_or_session(world):
    h,event,now,owners,life=world
    event('a','open');saved=json.loads(h.path.read_text())
    now[0]+=3
    with patch('agent_pets_habitat.model.write_json_atomic',side_effect=OSError('disk full')):
        with pytest.raises(OSError):event('a','prompt')
    assert json.loads(h.path.read_text())==saved
    assert h.sessions['codex:a'].base=='idle'
    assert h.liveness==saved['liveness']


def test_close_parked_session_does_not_emit_a_transient_restoration(world):
    h,event,now,owners,life=world
    event('a','open');now[0]+=6;h.reconcile_lifetimes()
    updates=h.subscribe();assert updates.get_nowait()['sessions']==[]
    event('a','close')
    assert 'codex:a' not in h.sessions
    assert updates.empty()


def test_shared_owner_exit_parks_and_late_completion_preserves_identity(world):
    h,event,now,owners,life=world
    owners[10,'shared']=('alive',False)
    event('a','prompt',owner_pid=10,owner_start='shared')
    event('a','approval',ref='wait',owner_pid=10,owner_start='shared')
    order=h.sessions['codex:a'].order
    owners[10,'shared']=('gone',False);h.reconcile_lifetimes()
    assert not visible(h) and h.sessions['codex:a'].waits=={'wait':'approval'}
    event('a','done',ref='wait')
    assert visible(h)==['codex:a'] and h.sessions['codex:a'].order==order


def test_missing_ancestor_does_not_discard_verified_living_owner(world):
    h,event,now,owners,life=world
    owners[10,'dedicated']=('alive',True)
    event('a','open',owner_pid=10,owner_start='dedicated')
    event('a','prompt')
    now[0]+=1000;h.reconcile_lifetimes()
    assert visible(h)==['codex:a']


def test_old_login_close_cannot_remove_a_current_login_chat(world):
    h,event,now,owners,life=world
    event('a','prompt');event('a','approval',ref='wait')
    h.apply(Signal('codex','a','close'),observed=1,ingress={'epoch':'prior-login','awake':1})
    assert visible(h)==['codex:a'] and h.sessions['codex:a'].waits=={'wait':'approval'}
    now[0]+=61;h.reconcile_lifetimes()
    assert not visible(h)
    h.apply(Signal('codex','a','close'),observed=1,ingress={'epoch':'prior-login','awake':1})
    assert h.sessions['codex:a'].waits=={'wait':'approval'}
