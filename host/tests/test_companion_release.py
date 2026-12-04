import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
import zipfile

import pytest
from agent_pets_habitat import companion_release as release, companion_update as update
from agent_pets_habitat import demand, installer, runtime

ROOT=Path(__file__).resolve().parents[2]


@pytest.fixture
def descriptor():
    return json.loads((Path(__file__).parent/'fixtures/companion-release.json').read_text())


@pytest.mark.parametrize('path,value',[
    (('wheel','url'),'https://example.com/download.whl'),
    (('wheel','sha256'),"abc' && echo unsafe"),
    (('wheel','size'),True),
    (('wheel','file'),'../../other.whl'),
    (('firmware','version'),'0.2.4'),
    (('firmware','layout'),'other-layout'),
    (('source',),'not-a-commit'),
    (('web_url',),'https://pets.giosch.com.evil.example/device/'),
])
def test_invalid_release_is_never_an_install_command(descriptor,path,value):
    target=descriptor
    for key in path[:-1]:target=target[key]
    target[path[-1]]=value
    with pytest.raises(ValueError):release.install_command(descriptor)


def test_versions_never_offer_an_older_release(descriptor):
    assert release.check('0.2.0a6',release=descriptor)['available']
    assert not release.check('0.3.0',release=descriptor)['available']
    assert not release.check('0.4.0rc1',release=descriptor)['available']
    assert release.version_key('0.3.0a9')<release.version_key('0.3.0b1')<release.version_key('0.3.0rc1')<release.version_key('0.3.0')


def test_default_update_feed_rejects_preview_without_mutating_install(descriptor,monkeypatch):
    descriptor['preview']=True
    monkeypatch.setattr(release,'urlopen',lambda *_args,**_kwargs:io.BytesIO(json.dumps(descriptor).encode()))
    with pytest.raises(ValueError,match='Keep using Agent Pets'):release.latest()


def test_update_check_is_read_only_and_install_remains_hash_pinned(descriptor,monkeypatch,tmp_path,capsys):
    monkeypatch.setattr(demand,'config',lambda _: {'marker':demand.MARKER,'enabled':True,'version':'0.2.0a6'})
    monkeypatch.setattr(release,'latest',lambda:descriptor)
    calls=[]
    def run(argv,**kwargs):
        calls.append(argv)
        return SimpleNamespace(stdout=str(tmp_path)+'\n')
    monkeypatch.setattr(update.subprocess,'run',run)
    monkeypatch.setattr(runtime,'supported',lambda:'uv')
    result=update.run(check_only=True)
    assert result['available'] and not calls
    update.run()
    assert calls[0]==['uv','tool','install','--force','--python','3.14','--no-python-downloads',
                      'agent-pets-habitat @ '+descriptor['wheel']['url']+'#sha256='+'a'*64]
    assert calls[1]==['uv','tool','dir']
    assert calls[2]==[str(tmp_path/'agent-pets-habitat/bin/agent-pets'),'setup','--sha256','a'*64]


def test_offline_update_does_not_call_uv(monkeypatch):
    monkeypatch.setattr(demand,'config',lambda _: {'marker':demand.MARKER,'enabled':True,'version':'0.3.0'})
    def offline():raise ValueError('offline')
    monkeypatch.setattr(release,'latest',offline)
    monkeypatch.setattr(update.subprocess,'run',lambda *_a,**_k:pytest.fail('Offline check changed installation'))
    with pytest.raises(ValueError,match='offline'):update.run()


@pytest.mark.parametrize('version',['0.3.0','0.3.1rc1','0.2.0a6'])
def test_stable_and_preview_wheels_retain_pin_checks(version,monkeypatch):
    direct={'url':'https://github.com/giosch/agent-pets/releases/download/companion-v'+version+'/a.whl',
            'archive_info':{'hashes':{'sha256':'a'*64}}}
    monkeypatch.setattr(runtime.importlib.metadata,'distribution',lambda _:SimpleNamespace(version=version,read_text=lambda _:json.dumps(direct)))
    assert runtime.own_wheel()[0]==version


def site_builder(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT/'tools'))
    spec=importlib.util.spec_from_file_location('checked_companion_site',ROOT/'tools/build_site.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def test_site_metadata_distinguishes_preview_and_refuses_wrong_wheel(descriptor,monkeypatch):
    module=site_builder(monkeypatch)
    tag=descriptor['tag'];prefix='https://github.com/giosch/agent-pets/releases/download/'+tag+'/'
    github={'tag_name':tag,'draft':False,'prerelease':True,'assets':[
        {'name':'companion.json','browser_download_url':prefix+'companion.json'},
        {'name':'web-setup.zip'},
        {'name':descriptor['wheel']['file'],'browser_download_url':descriptor['wheel']['url'],
         'size':descriptor['wheel']['size'],'digest':'sha256:'+descriptor['wheel']['sha256']}]}
    monkeypatch.setattr(module,'get',lambda *_a,**_k:json.dumps(descriptor).encode())
    assert module.release_metadata(github)['preview'] is True
    github['assets'][2]['digest']='sha256:'+'c'*64
    with pytest.raises(ValueError,match='wheel'):module.release_metadata(github)


def test_site_bundle_refuses_path_traversal_before_extracting(descriptor,monkeypatch,tmp_path):
    module=site_builder(monkeypatch)
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as archive:archive.writestr('../escaped','bad')
    raw=data.getvalue()
    github={'assets':[{'name':'web-setup.zip',
        'browser_download_url':'https://github.com/giosch/agent-pets/releases/download/'+descriptor['tag']+'/web-setup.zip',
        'digest':'sha256:'+hashlib.sha256(raw).hexdigest()}]}
    monkeypatch.setattr(module,'get',lambda *_a,**_k:raw)
    with pytest.raises(ValueError,match='Unexpected files'):module.extract_web(github,descriptor,tmp_path)
    assert not list(tmp_path.iterdir())


def test_new_preview_keeps_previous_versioned_setup_pages(monkeypatch,tmp_path):
    module=site_builder(monkeypatch)
    monkeypatch.setattr(module,'release_metadata',lambda value:value)
    def extract(_release,value,out):
        page=out/'device/releases'/value['version']/'index.html'
        page.parent.mkdir(parents=True,exist_ok=True)
        page.write_text(value['version'])
    monkeypatch.setattr(module,'extract_web',extract)
    versions=[{'version':'0.3.0','platform':'macos-arm64','preview':True},
              {'version':'0.3.1','platform':'macos-arm64','preview':True}]
    assert module.build(versions,tmp_path,accepted={})=={'candidate.json':'0.3.1'}
    assert json.loads((tmp_path/'candidate.json').read_text())['version']=='0.3.1'
    for version in ('0.3.0','0.3.1'):
        assert (tmp_path/'device/releases'/version/'index.html').read_text()==version


def test_promotion_retires_older_preview_feed_but_preserves_its_page(monkeypatch,tmp_path):
    module=site_builder(monkeypatch)
    monkeypatch.setattr(module,'release_metadata',lambda value:value)
    def extract(_release,value,out):
        page=out/'device/releases'/value['version']/'index.html'
        page.parent.mkdir(parents=True,exist_ok=True)
        page.write_text(value['version'])
    monkeypatch.setattr(module,'extract_web',extract)
    versions=[{'version':'0.3.0','platform':'macos-arm64','preview':True},
              {'version':'0.3.1','platform':'macos-arm64','preview':False}]
    assert module.build(versions,tmp_path,accepted={})=={'release.json':'0.3.1'}
    assert not (tmp_path/'candidate.json').exists()
    assert json.loads((tmp_path/'release.json').read_text())['version']=='0.3.1'
    assert (tmp_path/'device/releases/0.3.0/index.html').read_text()=='0.3.0'


def test_independent_desktop_promotion_requires_exact_wheel(monkeypatch,tmp_path,descriptor):
    module=site_builder(monkeypatch)
    monkeypatch.setattr(module,'release_metadata',lambda value:value)
    monkeypatch.setattr(module,'extract_web',lambda *_:None)
    descriptor.update(preview=True,preview_platforms=['windows-x64','ubuntu-26.04-x64'])
    pin={'version':descriptor['version'],'sha256':descriptor['wheel']['sha256']}
    selected=module.build([descriptor],tmp_path,accepted={'windows-x64':pin})
    assert set(selected)=={'candidate.json','platforms/windows-x64/release.json','platforms/ubuntu-26.04-x64/candidate.json'}
    assert json.loads((tmp_path/'platforms/windows-x64/release.json').read_text())['preview'] is False
    with pytest.raises(ValueError,match='Cannot verify'):
        module.build([descriptor],tmp_path,accepted={'windows-x64':{**pin,'sha256':'0'*64}})


def test_connections_update_check_is_authenticated_and_uses_companion_channel(descriptor,monkeypatch,tmp_path):
    import http.client
    import threading
    from agent_pets_habitat.model import Habitat
    from agent_pets_habitat.server import HabitatServer
    from agent_pets_habitat.themes import Themes
    (tmp_path/'demand.json').write_text(json.dumps({'version':'0.2.0a6'}))
    host=HabitatServer(0,Habitat(None),Themes(tmp_path/'packs'),directory=tmp_path)
    monkeypatch.setattr(release,'latest',lambda:descriptor)
    worker=threading.Thread(target=host.serve_forever);worker.start()
    try:
        for token,status in [('wrong',403),(host.management,200)]:
            connection=http.client.HTTPConnection('127.0.0.1',host.server_port,timeout=3)
            connection.request('POST','/manage',json.dumps({'action':'updates'}),
                {'Authorization':'Bearer '+token,'Content-Type':'application/json'})
            reply=connection.getresponse();data=reply.read();assert reply.status==status
            if status==200:
                result=json.loads(data);assert result['available']
                assert result['command']==release.install_command(descriptor)
                assert result['current']=='0.2.0a6'
            connection.close()
    finally:host.shutdown();host.server_close();worker.join(2)


def test_retired_write_paths_cannot_bypass_durable_ingress_or_web_ownership(tmp_path):
    import http.client
    import threading
    from unittest.mock import Mock
    from agent_pets_habitat.model import Habitat
    from agent_pets_habitat.server import HabitatServer
    from agent_pets_habitat.themes import Themes
    host = HabitatServer(0, Habitat(None), Themes(tmp_path/'packs'), directory=tmp_path)
    host.companion = Mock()
    worker = threading.Thread(target=host.serve_forever)
    worker.start()
    try:
        connection = http.client.HTTPConnection('127.0.0.1', host.server_port, timeout=3)
        connection.request('POST', '/internal/activity', b'{}', {'Authorization': 'Bearer '+host.key})
        response = connection.getresponse()
        assert response.status == 404
        response.read()
        connection.close()
        for action in ('device-update', 'login', 'uninstall'):
            connection = http.client.HTTPConnection('127.0.0.1', host.server_port, timeout=3)
            connection.request('POST', '/manage', json.dumps({'action': action}),
                               {'Authorization': 'Bearer '+host.management, 'Content-Type': 'application/json'})
            response = connection.getresponse()
            assert response.status == 400
            response.read()
            connection.close()
        assert host.habitat.snapshot()['sessions'] == []
        host.companion.request.assert_not_called()
    finally:
        host.shutdown()
        host.server_close()
        worker.join(2)
