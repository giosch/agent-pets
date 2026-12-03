"""Build the static welcome page, linking only an actual published gift DMG."""
import json
import os
from pathlib import Path
import re
import shutil
import urllib.request

root=Path(__file__).resolve().parents[1]
out=root/'site-output'
out.mkdir(exist_ok=True)
shutil.copytree(root/'site',out,dirs_exist_ok=True)
headers={'Accept':'application/vnd.github+json','User-Agent':'Agent-Pets-Site'}
if os.environ.get('GITHUB_TOKEN'):
    headers['Authorization']='Bearer '+os.environ['GITHUB_TOKEN']
request=urllib.request.Request('https://api.github.com/repos/giosch/agent-pets/releases?per_page=100',headers=headers)
with urllib.request.urlopen(request,timeout=20) as response:
    releases=json.load(response)
candidates=[]
for release in releases:
    match=re.fullmatch(r'gift-v(\d+)\.(\d+)\.(\d+)',release['tag_name'])
    if not match or release['draft'] or release['prerelease']: continue
    version=release['tag_name'][6:]
    name=f'Agent-Pets-{version}-darwin-arm64.dmg'
    expected=f'https://github.com/giosch/agent-pets/releases/download/{release["tag_name"]}/{name}'
    for asset in release['assets']:
        if asset['name']==name and asset['browser_download_url']==expected:
            candidates.append((tuple(map(int,match.groups())),{'version':version,'url':expected,'sha256':asset.get('digest')}))
if candidates:
    (out/'release.json').write_text(json.dumps(max(candidates,key=lambda x:x[0])[1],indent=2)+'\n')
else:
    (out/'release.json').unlink(missing_ok=True)
print('Built welcome page; '+('published gift download available' if candidates else 'no accepted gift release yet'))
