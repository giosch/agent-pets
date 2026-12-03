from contextlib import contextmanager
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from agent_pets_habitat import demand,installer as gift,runtime as pre
from agent_pets_habitat.hooks import configure,config_path


@pytest.fixture
def install_world(tmp_path,monkeypatch):
    root=tmp_path/'gift-runtime';state=tmp_path/'gift-state';legacy=tmp_path/'preflight-state'
    legacy.mkdir()
    monkeypatch.setattr(gift,'profile',lambda:state)
    monkeypatch.setattr(gift,'install_root',lambda:root)
    monkeypatch.setattr(pre,'supported',lambda:'uv')
    monkeypatch.setattr(demand,'activate',lambda *_,**__:True)
    monkeypatch.setattr(demand,'login_epoch',lambda **_:'login')
    monkeypatch.setattr(demand,'bootout',lambda *_,**__:None)
    monkeypatch.setenv('CODEX_HOME',str(tmp_path/'codex'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR',str(tmp_path/'claude'))
    @contextmanager
    def gate(directory):
        directory.mkdir(parents=True,exist_ok=True)
        yield
    monkeypatch.setattr(demand,'gate',gate)
    monkeypatch.setattr(gift,'maintenance_lock',gate)
    def provision(*args,**kwargs):
        root.mkdir(exist_ok=True)
        demand.atomic(root/'installation.json',{'marker':gift.ROOT_MARKER})
        return root/'agent-pets','0.3.1'
    monkeypatch.setattr(pre,'provision',provision)
    return root,state,legacy




def test_fresh_gift_does_not_remove_other_desktop_profile_hooks(install_world,monkeypatch):
    root,state,legacy=install_world
    other=legacy.parent/'desktop-state'
    configure('codex',other)
    path=config_path('codex');original=path.read_bytes()
    monkeypatch.setattr(gift,'verified_worker',lambda *_:{'port':1,'management':'key'})
    gift.setup(no_open=True)
    assert path.read_bytes()==original


def test_upgrade_failure_restores_runtime_pointer_and_paused_upgrade_stays_paused(install_world,monkeypatch):
    root,state,legacy=install_world
    state.mkdir();root.mkdir()
    settings={'marker':demand.MARKER,'enabled':True,'paused':False,'activation':'ready','generation':'a'*32,
              'version':'0.3.0','launcher':str(root/'agent-pets'),'runner':str(root/'demand-runner'),'plist':str(root/'old.plist')}
    demand.atomic(state/'demand.json',settings)
    (root/'current-release').write_text('0.3.0\n');(root/'agent-pets').write_text('old launcher')
    monkeypatch.setattr(gift,'quiesce',lambda *_:None)
    monkeypatch.setattr(gift,'verified_worker',lambda *_:(_ for _ in ()).throw(RuntimeError('broken runtime')))
    with pytest.raises(RuntimeError,match='broken runtime'):gift.setup(no_open=True)
    assert (root/'current-release').read_text()=='0.3.0\n'
    assert (root/'agent-pets').read_text()=='old launcher'
    assert demand.config(state)['version']=='0.3.0'
    settings.update(paused=True);demand.atomic(state/'demand.json',settings)
    result=gift.setup(no_open=True)
    assert result['paused'] is True
    assert not list((state/'wake').glob('*/run'))
    with patch.object(demand,'activate',side_effect=AssertionError('paused setup must not activate')):
        again=gift.setup(no_open=True)
    assert again['previous_version']=='0.3.0'


def test_interrupted_switch_journal_is_recovered_before_next_maintenance(install_world,monkeypatch):
    from agent_pets_habitat.install_transaction import begin,recover
    root,state,legacy=install_world
    root.mkdir();state.mkdir()
    old={'marker':demand.MARKER,'enabled':True,'paused':True,'activation':'ready','generation':'a'*32,
         'version':'0.3.0','directory':str(state),'launcher':str(root/'agent-pets'),'runner':str(root/'demand-runner')}
    demand.atomic(state/'demand.json',old)
    (root/'current-release').write_text('0.3.0\n');(root/'agent-pets').write_text('old launcher')
    files=('agent-pets','current-release','demand-runner','demand-startup')
    begin(state,root,previous=old,old_pre={},source=state,selected=[],originals={},paths={},
          backup={name:(root/name).read_bytes() if (root/name).exists() else None for name in files})
    # Process disappeared after selecting the new pointer; no Python finally ran.
    (root/'current-release').write_text('broken-candidate\n');(root/'agent-pets').write_text('broken launcher')
    demand.atomic(state/'demand.json',{**old,'generation':'b'*32,'activation':'registering','paused':False})
    demand.create_demand(state,demand.config(state))
    with patch.object(demand,'activate') as activated:
        assert recover(state,root)
        activated.assert_not_called()
    assert (root/'current-release').read_text()=='0.3.0\n'
    assert (root/'agent-pets').read_text()=='old launcher'
    assert demand.config(state)['paused']
    assert not list((state/'wake').glob('*/run'))
    assert not (state/'transaction.json').exists()


def test_recovery_keeps_new_hook_events_during_bootout(install_world,monkeypatch):
    from agent_pets_habitat.install_transaction import begin,recover
    from agent_pets_habitat.adapters import Signal
    from agent_pets_habitat.inbox import pending
    root,state,legacy=install_world
    root.mkdir();state.mkdir()
    settings={'marker':demand.MARKER,'enabled':True,'paused':False,'activation':'ready','generation':'a'*32,
        'version':'0.3.0','directory':str(state),'launcher':str(root/'agent-pets'),'runner':str(root/'demand-runner')}
    demand.atomic(state/'demand.json',settings)
    files=('agent-pets','current-release','demand-runner','demand-startup')
    begin(state,root,previous=settings,old_pre={},source=state,selected=[],originals={},paths={},backup={name:None for name in files})
    monkeypatch.setattr(demand,'bootout',lambda *_,**__:demand.enqueue_signal(state,Signal('codex','arrived','prompt')))
    assert recover(state,root)
    assert pending(state) and demand.marker(state,demand.config(state)).exists()
    assert demand.config(state)['revision']==2


def test_current_preview_upgrade_failure_restores_mixed_hook_groups(install_world, monkeypatch):
    root, state, _ = install_world
    root.mkdir()
    state.mkdir()
    previous = {'marker': demand.MARKER, 'enabled': True, 'paused': False,
                'activation': 'ready', 'generation': 'a'*32, 'version': '0.3.0',
                'directory': str(state), 'launcher': str(root/'agent-pets'),
                'runner': str(root/'demand-runner')}
    demand.atomic(state/'demand.json', previous)
    (root/'current-release').write_text('0.3.0\n')
    (root/'agent-pets').write_text('previous stable launcher')
    for source in ('claude', 'codex'):
        configure(source, state)
    originals = {}
    for source in ('claude', 'codex'):
        path = config_path(source)
        value = json.loads(path.read_text())
        value['hooks']['Stop'][0]['hooks'].append({'type': 'command', 'command': 'echo unrelated'})
        value['hooks']['Stop'].append({'hooks': [{'type': 'command', 'command': 'echo another integration'}]})
        path.write_text(json.dumps(value))
        originals[source] = value
    monkeypatch.setattr(gift, 'quiesce', lambda *_: None)
    def failed_worker(*_):
        raise RuntimeError('replacement failed')
    monkeypatch.setattr(gift, 'verified_worker', failed_worker)
    with pytest.raises(RuntimeError, match='replacement failed'):
        gift.setup(no_open=True)
    assert (root/'current-release').read_text() == '0.3.0\n'
    assert (root/'agent-pets').read_text() == 'previous stable launcher'
    assert demand.config(state)['version'] == '0.3.0'
    for source, value in originals.items():
        assert json.loads(config_path(source).read_text()) == value


@pytest.mark.parametrize('arguments',[['status'],['--state-dir','custom','status']])
def test_status_cli_is_read_only_for_public_and_existing_commands(install_world,monkeypatch,capsys,arguments):
    import habitat
    root,state,_=install_world
    state.mkdir()
    demand.atomic(state/'demand.json',{'marker':demand.MARKER,'enabled':True,'paused':True,'version':'0.3.1'})
    previous=(state/'demand.json').read_bytes()
    monkeypatch.setattr('sys.argv',['agent-pets',*arguments])
    with patch.object(demand,'activate',side_effect=AssertionError('Status must never wake a worker')):
        habitat.main()
    report=json.loads(capsys.readouterr().out)
    assert report['running'] is False and report['paused'] is True
    assert (state/'demand.json').read_bytes()==previous and not root.exists()



def test_setup_cli_accepts_plain_command_and_existing_install_pin(install_world,monkeypatch):
    import habitat
    monkeypatch.setattr(gift,'verified_worker',lambda *_:{'port':1,'management':'key'})
    monkeypatch.setattr('sys.argv',['agent-pets','setup','--no-open','--sha256','a'*64])
    habitat.main()
    assert demand.config(install_world[1])['enabled']


def test_help_uses_public_commands_and_no_old_namespace(install_world,monkeypatch,capsys):
    import habitat
    monkeypatch.setattr('sys.argv',['agent-pets','--help'])
    with pytest.raises(SystemExit) as result:habitat.main()
    assert result.value.code==0
    help_text=capsys.readouterr().out
    assert 'gift' not in help_text and 'demand-worker' not in help_text
    assert all(action in help_text for action in ('status','pause','resume','settings','rollback','uninstall'))
