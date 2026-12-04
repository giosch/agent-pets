"""Build Pages from checked companion releases; keep preview promotion explicit."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'host'))
from agent_pets_habitat.companion_release import TARGETS,validate,version_key


def get(url,limit,*,api=False):
    headers = {'User-Agent':'Agent-Pets-Site'}
    if api:
        headers['Accept'] = 'application/vnd.github+json'
        if os.environ.get('GITHUB_TOKEN'):headers['Authorization'] = 'Bearer '+os.environ['GITHUB_TOKEN']
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=30) as reply:
        data = reply.read(limit+1)
    if len(data)>limit:raise ValueError('Release asset exceeds its size limit')
    return data


def release_metadata(release):
    if release['draft'] or not release['tag_name'].startswith('companion-v'):return None
    assets = {asset['name']:asset for asset in release['assets']}
    if not {'companion.json','web-setup.zip'} <= assets.keys():return None
    descriptor = assets['companion.json']
    expected = f'https://github.com/giosch/agent-pets/releases/download/{release["tag_name"]}/companion.json'
    if descriptor['browser_download_url'] != expected:raise ValueError('Unexpected metadata download')
    value = validate(json.loads(get(expected,65536)))
    if value['tag'] != release['tag_name']:raise ValueError('Metadata belongs to another release')
    wheel = assets.get(value['wheel']['file'],{})
    if (wheel.get('browser_download_url') != value['wheel']['url'] or wheel.get('size') != value['wheel']['size'] or
            wheel.get('digest') != 'sha256:'+value['wheel']['sha256']):
        raise ValueError('Published wheel does not match release metadata')
    return {**value,'preview':bool(release['prerelease'])}


def extract_web(release,value,out):
    asset = next(a for a in release['assets'] if a['name']=='web-setup.zip')
    expected = f'https://github.com/giosch/agent-pets/releases/download/{value["tag"]}/web-setup.zip'
    if asset['browser_download_url'] != expected:raise ValueError('Unexpected browser bundle address')
    data = get(expected,15*1024*1024)
    if 'sha256:'+hashlib.sha256(data).hexdigest() != asset.get('digest'):
        raise ValueError('Browser bundle digest differs')
    target = out/'device/releases'/value['version']
    allowed = {'index.html','app.css','app.mjs','protocol.mjs','sw.mjs','bundle.json','firmware/release.json','firmware/firmware.bin'}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if set(archive.namelist()) != allowed or len(archive.infolist()) != len(allowed):
            raise ValueError('Unexpected files in browser bundle')
        files = {}
        for name in allowed:
            if archive.getinfo(name).file_size > 5*1024*1024:raise ValueError('Oversized browser file')
            files[name] = archive.read(name)
    bundle = json.loads(files['bundle.json'])
    hashes = {name:hashlib.sha256(content).hexdigest() for name,content in files.items() if name!='bundle.json'}
    if bundle != {'build':value['source'],'files':hashes}:raise ValueError('Incomplete browser cache bundle')
    if json.loads(files['firmware/release.json']) != value['firmware']:
        raise ValueError('Browser metadata differs from matching firmware')
    image = files['firmware/firmware.bin']
    if len(image)!=value['firmware']['size'] or hashlib.sha256(image).hexdigest()!=value['firmware']['sha256']:
        raise ValueError('Browser firmware differs from the companion release')
    for name,content in files.items():
        path=target/name;path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists() and path.read_bytes()!=content:raise ValueError('Immutable browser release already differs')
        path.write_bytes(content)


def build(releases,out,accepted=None):
    if accepted is None:
        accepted=json.loads((ROOT/'tools/accepted_desktops.json').read_text())
    out.mkdir(parents=True,exist_ok=True)
    shutil.copytree(ROOT/'site',out,dirs_exist_ok=True)
    # /device/ resolves the accepted version; versioned releases carry the actual
    # updater. Copy the unversioned source UI only into release bundles.
    shutil.copyfile(ROOT/'site/device/welcome.html',out/'device/index.html')
    selected = {}
    for release in releases:
        value=release_metadata(release)
        if value is None:continue
        # A newer preview changes the current-download feed, not the existence
        # of previously published versioned pages and their offline bookmarks.
        extract_web(release,value,out)
        if value['platform'] == TARGETS['darwin']:
            key='candidate.json' if value['preview'] else 'release.json'
            if key not in selected or version_key(value['version'])>version_key(selected[key][1]['version']):
                selected[key]=(release,value)
        for platform in value.get('preview_platforms',[]):
            if platform not in (TARGETS['win32'],TARGETS['linux']):
                raise ValueError('Unknown desktop release target')
            pinned = accepted.get(platform)
            stable = pinned == {'version':value['version'],'sha256':value['wheel']['sha256']}
            if stable and version_key(value['version'])[3] != 3:
                raise ValueError('A prerelease version cannot enter an accepted channel')
            feed = 'release.json' if stable else 'candidate.json'
            target_key = f'platforms/{platform}/{feed}'
            if target_key not in selected or version_key(value['version']) > version_key(selected[target_key][1]['version']):
                selected[target_key] = release, {**value,'platform':platform,'preview':not stable}
    for platform in accepted:
        if f'platforms/{platform}/release.json' not in selected:
            raise ValueError(f'Cannot verify the accepted wheel for {platform}')
    keys=[]
    for prefix in ('',f"platforms/{TARGETS['win32']}/",f"platforms/{TARGETS['linux']}/"):
        stable, preview = prefix+'release.json', prefix+'candidate.json'
        if stable in selected and preview in selected and version_key(selected[preview][1]['version']) <= version_key(selected[stable][1]['version']):
            selected.pop(preview)
        keys.extend((stable,preview))
    for key in keys:
        if key not in selected:
            (out/key).unlink(missing_ok=True);continue
        release,value=selected[key]
        (out/key).parent.mkdir(parents=True,exist_ok=True)
        (out/key).write_text(json.dumps(value,indent=2)+'\n')
    return {key:value['version'] for key,(_,value) in selected.items()}


if __name__ == '__main__':
    releases=json.loads(get('https://api.github.com/repos/giosch/agent-pets/releases?per_page=100',2*1024*1024,api=True))
    print(json.dumps(build(releases,ROOT/'site-output')))
