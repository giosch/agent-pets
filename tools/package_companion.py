"""Assemble immutable, matching Python/browser/firmware release assets."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'host'))
from agent_pets_habitat.companion_release import validate, install_command
from build_firmware import manifest
from package_web_setup import UI, package
from agent_pets_habitat.web_setup import verify_bundle


def prepare(firmware):
    metadata = json.loads((firmware/'release.json').read_text())
    assert manifest((firmware/'firmware.bin').read_bytes(),metadata['version'],metadata['build']) == metadata
    target = ROOT/'host/agent_pets_habitat/firmware'
    target.mkdir(exist_ok=True)
    for name in ('firmware.bin','release.json'):shutil.copyfile(firmware/name,target/name)
    package(firmware,ROOT/'host/agent_pets_habitat/web_setup_assets')


def finish(firmware, folder, *, desktop_only=False):
    wheels = list(folder.glob('agent_pets_habitat-*-py3-none-any.whl'))
    if len(wheels) != 1:raise ValueError('Expected exactly one wheel')
    wheel = wheels[0]
    version = wheel.name.removeprefix('agent_pets_habitat-').removesuffix('-py3-none-any.whl')
    meta = json.loads((firmware/'release.json').read_text())
    data = (firmware/'firmware.bin').read_bytes()
    if manifest(data,version,meta['build']) != meta:raise ValueError('Firmware and wheel versions differ')
    web = folder/'web-setup'
    if desktop_only:
        # A previously built wheel is authoritative, including its text-file line endings.
        web.mkdir()
        with zipfile.ZipFile(wheel) as archive:
            for name in (*UI, 'bundle.json', 'firmware/release.json', 'firmware/firmware.bin'):
                path = web / name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(archive.read('agent_pets_habitat/web_setup_assets/'+name))
        if (verify_bundle(web)['build'] != meta['build'] or json.loads((web/'firmware/release.json').read_bytes()) != meta
                or (web/'firmware/firmware.bin').read_bytes() != data):
            raise ValueError('The wheel contains a different browser or firmware release')
    else:
        package(firmware,web)
    # Check the wheel really carries the same updater and image, not just a
    # matching filename or a stale package cache from a previous build.
    with zipfile.ZipFile(wheel) as archive:
        for path in web.rglob('*'):
            if path.is_file():
                assert archive.read('agent_pets_habitat/web_setup_assets/'+path.relative_to(web).as_posix()) == path.read_bytes()
        for name in ('firmware.bin','release.json'):
            assert archive.read('agent_pets_habitat/firmware/'+name) == (firmware/name).read_bytes()
    value = validate({'schema':1,'version':version,'tag':'companion-v'+version,
        'source':meta['build'],'platform':'windows-x64' if desktop_only else 'macos-arm64','python':'3.14','onboarding':'live-pet',
        'preview_platforms':['windows-x64','ubuntu-26.04-x64'],
        'wheel':{'file':wheel.name,'url':f'https://github.com/giosch/agent-pets/releases/download/companion-v{version}/{wheel.name}',
                 'size':wheel.stat().st_size,'sha256':hashlib.sha256(wheel.read_bytes()).hexdigest()},
        'firmware':meta,'web_url':f'https://pets.giosch.com/device/releases/{version}/'})
    (folder/'companion.json').write_text(json.dumps(value,indent=2)+'\n')
    if desktop_only:
        instructions = '\n\n'.join(label + '\n' + install_command({**value,'platform':target})
                                   for label,target in [('Windows 11 x64 (PowerShell)','windows-x64'),
                                                        ('Ubuntu Desktop 26.04 x64 (terminal)','ubuntu-26.04-x64')])
    else:
        instructions = install_command(value)
    (folder/'INSTALL.txt').write_text(instructions+'\n')
    with zipfile.ZipFile(folder/'web-setup.zip','w',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(web.rglob('*')):
            if path.is_file():archive.write(path,path.relative_to(web).as_posix())
    shutil.copyfile(firmware/'firmware.bin',folder/'firmware.bin')
    shutil.copyfile(firmware/'release.json',folder/'firmware-release.json')
    with zipfile.ZipFile(folder/'maker-recovery.zip','w',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(firmware.iterdir()):
            if path.is_file():archive.write(path,path.name)
        archive.write(ROOT/'docs/recovery.md','MAKER-INSTRUCTIONS.md')
        archive.write(ROOT/'docs/recovery.md','recovery.md')
        archive.write(ROOT/'docs/companion-release.md','companion-release.md')
        baseline=ROOT/'firmware/recovery/es3c35p-ab4m-v1'
        baseline_meta=json.loads((baseline/'release.json').read_text())
        baseline_image=(baseline/'firmware.bin').read_bytes()
        assert manifest(baseline_image,baseline_meta['version'],baseline_meta['build'])==baseline_meta
        assert baseline_meta['sha256']=='c7b3b8546a7c15f4f51d727ae01437f8dbf7fde128a6fd67882ab9cfbaad29c2'
        for name in ('firmware.bin','release.json'):archive.write(baseline/name,'known-good/'+name)
    files = sorted(path for path in folder.iterdir() if path.is_file() and path.name != 'SHA256SUMS')
    (folder/'SHA256SUMS').write_text(''.join(hashlib.sha256(path.read_bytes()).hexdigest()+'  '+path.name+'\n' for path in files))
    return value


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('prepare','finish'))
    parser.add_argument('--firmware',type=Path,required=True)
    parser.add_argument('--out',type=Path,default=Path('companion-release'))
    parser.add_argument('--desktop-only',action='store_true',help='Publish for Windows and Ubuntu on their own channels')
    args = parser.parse_args()
    if args.action == 'prepare':prepare(args.firmware)
    else:print(json.dumps(finish(args.firmware,args.out,desktop_only=args.desktop_only),indent=2))
