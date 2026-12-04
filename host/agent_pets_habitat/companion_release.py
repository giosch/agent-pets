"""One pinned release description for the website and Python companion."""
import json
import re
import shlex
import sys
from urllib.error import HTTPError
from urllib.request import urlopen

REPOSITORY = 'giosch/agent-pets'
FEED = 'https://pets.giosch.com/release.json'
VERSION = r'\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?'
CONTROL = '"$(uv tool dir)/agent-pets-habitat/bin/agent-pets"'
TARGETS = {"darwin":"macos-arm64", "win32":"windows-x64", "linux":"ubuntu-26.04-x64"}
WINDOWS_CONTROL = "& (Join-Path (uv tool dir) 'agent-pets-habitat/Scripts/python.exe') -I -m agent_pets_habitat.cli"


def version_key(value):
    match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?', value)
    if not match:raise ValueError('Invalid companion version')
    major, minor, patch, stage, number = match.groups()
    return (int(major), int(minor), int(patch), {'a':0,'b':1,'rc':2,None:3}[stage], int(number or 0))


def validate(value):
    if not isinstance(value, dict) or value.get('schema') != 1:
        raise ValueError('Unsupported companion release metadata')
    version = value.get('version', '')
    version_key(version)
    if value.get('platform') not in TARGETS.values() or value.get('python') != '3.14':
        raise ValueError('Unsupported companion release platform or Python version')
    if value.get('tag') != 'companion-v' + version:
        raise ValueError('Release tag and version differ')
    if not re.fullmatch('[a-f0-9]{40}', value.get('source', '')):
        raise ValueError('Missing release source identity')
    wheel = value.get('wheel', {})
    name = f'agent_pets_habitat-{version}-py3-none-any.whl'
    expected = f'https://github.com/{REPOSITORY}/releases/download/companion-v{version}/{name}'
    if wheel.get('file') != name or wheel.get('url') != expected:
        raise ValueError('Unexpected companion download address')
    if not re.fullmatch('[a-f0-9]{64}', wheel.get('sha256', '')):
        raise ValueError('Missing companion SHA-256')
    if type(wheel.get('size')) is not int or not 0 < wheel['size'] <= 50 * 1024 * 1024:
        raise ValueError('Unexpected companion package size')
    firmware = value.get('firmware', {})
    if (firmware.get('version') != version or firmware.get('board') != 'es3c35p' or
            firmware.get('layout') != 'ab4m-v1' or firmware.get('build') != value['source'] or
            type(firmware.get('size')) is not int or not 0 < firmware['size'] <= 0x400000 or
            not re.fullmatch('[a-f0-9]{64}', firmware.get('sha256', ''))):
        raise ValueError('Unexpected matching display firmware')
    expected_web = f'https://pets.giosch.com/device/releases/{version}/'
    if value.get('web_url') != expected_web:
        raise ValueError('Unexpected display setup address')
    return value


def install_command(value):
    release = validate(value)
    wheel = release['wheel']
    requirement = 'agent-pets-habitat @ ' + wheel['url'] + '#sha256=' + wheel['sha256']
    if release['platform'] == 'windows-x64':
        return ("uv tool install --force --python 3.14 --no-python-downloads '" + requirement +
                "'; if ($LASTEXITCODE -eq 0) { " + WINDOWS_CONTROL + " setup --sha256 " + wheel['sha256'] + " }")
    return ('uv tool install --force --python 3.14 --no-python-downloads ' + shlex.quote(requirement) +
            ' && ' + CONTROL + ' setup --sha256 ' + wheel['sha256'])


def latest():
    platform = TARGETS.get(sys.platform)
    if not platform:
        raise ValueError('No companion release channel for this platform')
    feed = FEED if platform == 'macos-arm64' else f'https://pets.giosch.com/platforms/{platform}/release.json'
    try:
        with urlopen(feed, timeout=8) as response:
            raw = response.read(64 * 1024 + 1)
        if len(raw) > 64 * 1024:raise ValueError('Release metadata is too large')
        value = validate(json.loads(raw))
        if value['platform'] != platform:
            raise ValueError('Companion release belongs to a different platform')
        # A preview must be explicitly installed from its test page, never
        # offered automatically to a normal recipient installation.
        if value.get('preview') or version_key(value['version'])[3] != 3:
            raise ValueError('No accepted companion release has been published')
        return value
    except HTTPError as error:
        if error.code == 404:
            raise ValueError('No accepted companion release is published yet. Keep using your installed preview.') from error
        raise ValueError('Could not check companion updates. Keep using Agent Pets and try again when online.') from error
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise ValueError('Could not check companion updates. Keep using Agent Pets and try again when online.') from error


def check(current, *, release=None):
    value = latest() if release is None else validate(release)
    return {'version':value['version'], 'current':current,
            'available':version_key(value['version']) > version_key(current),
            'command':install_command(value), 'url':'https://pets.giosch.com/#updates'}
