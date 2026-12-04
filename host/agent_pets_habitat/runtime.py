"""Pinned native runtime provisioning for the on-demand Mac companion."""
import importlib.metadata
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import webbrowser
from . import native_host
from urllib.parse import urlsplit
from urllib.request import url2pathname

# Existing installed identity: changing this requires an explicit data migration.
MARKER = "Agent Pets Python gift installation v1"

def read(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default

def atomic(path, value):
    from .storage import atomic as replace
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    replace(path, (json.dumps(value, indent=2) + "\n").encode(), 0o600)

def supported():
    native_host.target()
    if sys.version_info[:2] != (3, 14):
        raise RuntimeError("Install the companion with uv tool install --python 3.14")
    uv = shutil.which("uv")
    if not uv:
        raise RuntimeError("An existing uv installation is required; no installer was run")
    return uv

def own_wheel(expected_hash=None,verified_root=None):
    dist = importlib.metadata.distribution("agent-pets-habitat")
    version = dist.version
    from .companion_release import VERSION
    if not re.fullmatch(VERSION, version):
        raise RuntimeError("Use the version-pinned Agent Pets wheel")
    direct = json.loads(dist.read_text("direct_url.json") or "{}")
    url = direct.get("url", "")
    parsed = urlsplit(url)
    if parsed.scheme not in {"file", "https"} or not parsed.path.endswith(".whl") or parsed.username or parsed.password:
        raise RuntimeError("Install the companion from its published wheel URL")
    archive = direct.get("archive_info", {})
    digest = archive.get("hashes", {}).get("sha256")
    if not digest and archive.get("hash", "").startswith("sha256="):
        digest = archive["hash"].split("=", 1)[1]
    # uv legitimately writes an empty archive_info for wheel URL installs.
    # The published command supplies its pin explicitly; local CI files can
    # be hashed directly. Never invent or silently omit an integrity pin.
    if expected_hash:
        if digest and digest != expected_hash:
            raise RuntimeError("The wheel hash does not match the pinned wheel")
        digest = expected_hash
    if not digest and parsed.scheme == "file":
        digest = hashlib.sha256(Path(url2pathname(parsed.path)).read_bytes()).hexdigest()
    if not digest:
        verified = read((verified_root or default_install_root()) / "releases" / version / "verified.json", {})
        if verified.get("source") == url.split("#", 1)[0]:
            digest = verified.get("sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise RuntimeError("Use the published setup command with its --sha256 pin")
    return version, url.split("#", 1)[0] + "#sha256=" + digest, digest

def provision(root, uv, expected_hash=None, *, owner_marker=MARKER):
    version, wheel, digest = own_wheel(expected_hash,root)
    marker = root / "installation.json"
    if root.exists() and read(marker, {}).get("marker") != owner_marker:
        raise RuntimeError(f"Refusing to replace an unrecognized installation: {root}")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    atomic(marker, {"marker": owner_marker})
    release = root / "releases" / version
    python = native_host.venv_python(release)
    accepted = {"version": version, "sha256": digest, "source": wheel.split("#", 1)[0]}
    if read(release / "verified.json") != accepted:
        if release.exists():
            incomplete=read(release/'provisioning.json',{})
            active=(root/'current-release').read_text().strip() if (root/'current-release').is_file() else None
            if (incomplete=={'marker':owner_marker,**accepted} and active!=version and
                    not release.is_symlink() and release.resolve().is_relative_to(root.resolve())):
                shutil.rmtree(release)  # Only our known, interrupted, non-selected candidate.
            else:raise RuntimeError("An incomplete or unrecognized runtime exists; it was preserved")
        release.mkdir(parents=True)
        atomic(release/'provisioning.json',{'marker':owner_marker,**accepted})
        try:
            subprocess.run([uv, "venv", "--python", sys._base_executable, str(release / "venv")], check=True)
            subprocess.run([uv, "pip", "install", "--python", str(python), "--only-binary=:all:",
                            "--constraint", str(Path(__file__).with_name("runtime-constraints.txt")),
                            "agent-pets-habitat[usb,bluetooth] @ " + wheel], check=True)
            subprocess.run([str(python), "-m", "agent_pets_habitat.cli", "self-test"], check=True)
            backend = {"darwin":"corebluetooth", "win32":"winrt", "linux":"bluezdbus"}[sys.platform]
            subprocess.run([str(python), "-c", "import serial; from agent_pets_habitat.hid_display import load_hid; "
                            f"load_hid(); import bleak.backends.{backend}.client"], check=True)
            atomic(release / "verified.json", accepted)
            (release/'provisioning.json').unlink(missing_ok=True)
        except BaseException:
            # Only this newly created release is removed. Never move a venv:
            # its installed scripts contain absolute interpreter paths.
            shutil.rmtree(release)
            raise
    return root / "agent-pets", version


def open_page(directory):
    from .control import control
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        info = control(directory, "ping")
        if info:
            url = f"http://127.0.0.1:{info['port']}/connections#manage={info['management']}"
            open_connections(url)
            return info
        time.sleep(.2)
    error = read(directory / "activation-error.json", {})
    raise RuntimeError(error.get("message", f"Companion did not start; see {directory / 'host.log'}"))


def open_connections(url):
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/open", "-b", "com.google.Chrome", url], check=True)
    elif not webbrowser.open(url):
        raise RuntimeError("Open Connections from a graphical desktop session")

def restore_hook_paths(config):
    paths = config.get("hook_paths", {})
    for source, variable in (("codex", "CODEX_HOME"), ("claude", "CLAUDE_CONFIG_DIR")):
        if source in paths:
            os.environ[variable] = str(Path(paths[source]).parent)


def default_install_root():
    from .installer import install_root
    return install_root()
