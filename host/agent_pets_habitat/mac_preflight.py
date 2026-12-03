"""Bounded managed-Mac feasibility gate, not the finished gift lifecycle.

Exercise the real companion and native transports in a persistent Python venv
owned by an explicitly demand-started launchd job. No GUI bundle, login registration, cloud
bridge, firmware writes, or permanent test process is installed.
"""
from contextlib import contextmanager
import importlib.metadata
import hashlib
import json
import os
from pathlib import Path
import platform
import plistlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import urlsplit
from urllib.request import url2pathname

LABEL = "io.agentpets.python-preflight"
MARKER = "Agent Pets Python preflight v1"
DURATION = 15 * 60
RETRY_WINDOW = 5 * 60


def profile():
    return Path.home() / ".agent-pets/mac-preflight"


def install_root():
    return Path.home() / "Library/Application Support/AgentPetsPreflight"


def read(path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default


def atomic(path, value):
    from .installation import atomic as replace
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    replace(path, (json.dumps(value, indent=2) + "\n").encode(), 0o600)


@contextmanager
def gate(directory):
    # Mac only in production; platform-independent unit tests use the same
    # critical-section boundary with their own deterministic lock fixture.
    import fcntl
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / "preflight.lock").open("a+b") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def supported():
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise RuntimeError("This candidate requires an Apple-silicon Mac")
    if int(platform.mac_ver()[0].split(".")[0]) < 15:
        raise RuntimeError("This candidate requires macOS 15 or newer")
    if sys.version_info[:2] != (3, 14):
        raise RuntimeError("Install this candidate with uv tool install --python 3.14")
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
        raise RuntimeError("Install the preflight from its published wheel URL")
    archive = direct.get("archive_info", {})
    digest = archive.get("hashes", {}).get("sha256")
    if not digest and archive.get("hash", "").startswith("sha256="):
        digest = archive["hash"].split("=", 1)[1]
    # uv legitimately writes an empty archive_info for wheel URL installs.
    # The published command supplies its pin explicitly; local CI files can
    # be hashed directly. Never invent or silently omit an integrity pin.
    if expected_hash:
        if digest and digest != expected_hash:
            raise RuntimeError("The wheel hash does not match the pinned candidate")
        digest = expected_hash
    if not digest and parsed.scheme == "file":
        digest = hashlib.sha256(Path(url2pathname(parsed.path)).read_bytes()).hexdigest()
    if not digest:
        verified = read((verified_root or install_root()) / "releases" / version / "verified.json", {})
        if verified.get("source") == url.split("#", 1)[0]:
            digest = verified.get("sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise RuntimeError("Use the published setup command with its --sha256 pin")
    return version, url.split("#", 1)[0] + "#sha256=" + digest, digest


def provision(root, uv, expected_hash=None, *, activate=True, owner_marker=MARKER):
    version, wheel, digest = own_wheel(expected_hash,root)
    marker = root / "installation.json"
    if root.exists() and read(marker, {}).get("marker") != owner_marker:
        raise RuntimeError(f"Refusing to replace an unrecognized installation: {root}")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    atomic(marker, {"marker": owner_marker})
    release = root / "releases" / version
    python = release / "venv/bin/python"
    accepted = {"version": version, "sha256": digest, "source": wheel.split("#", 1)[0]}
    if read(release / "verified.json") != accepted:
        if release.exists():
            incomplete=read(release/'provisioning.json',{})
            active=(root/'current-release').read_text().strip() if (root/'current-release').is_file() else None
            if (owner_marker!=MARKER and incomplete=={'marker':owner_marker,**accepted} and active!=version and
                    not release.is_symlink() and release.resolve().is_relative_to(root.resolve())):
                shutil.rmtree(release)  # Only our known, interrupted, non-selected candidate.
            else:raise RuntimeError("An incomplete or unrecognized runtime exists; it was preserved")
        release.mkdir(parents=True)
        atomic(release/'provisioning.json',{'marker':owner_marker,**accepted})
        try:
            subprocess.run([uv, "venv", "--python", sys._base_executable, str(release / "venv")], check=True)
            subprocess.run([uv, "pip", "install", "--python", str(python), "--only-binary=:all:",
                            "--constraint", str(Path(__file__).with_name("mac-preflight-constraints.txt")),
                            "agent-pets-habitat[usb,bluetooth] @ " + wheel], check=True)
            subprocess.run([str(python), "-m", "agent_pets_habitat.cli", "self-test"], check=True)
            subprocess.run([str(python), "-c", "import serial, bleak, hid; import bleak.backends.corebluetooth.client"], check=True)
            atomic(release / "verified.json", accepted)
            (release/'provisioning.json').unlink(missing_ok=True)
        except BaseException:
            # Only this newly created release is removed. Never move a venv:
            # its installed scripts contain absolute interpreter paths.
            shutil.rmtree(release)
            raise
    launcher = root / "agent-pets"
    from .installation import atomic as replace
    if activate:
        replace(launcher, ("#!/bin/sh\nexec " + shlex.quote(str(python)) +
                          ' -m agent_pets_habitat.cli "$@"\n').encode(), 0o700)
    return launcher, version


def job(directory, launcher):
    return {"Label": LABEL,
            "ProgramArguments": [str(launcher), "--state-dir", str(directory), "mac-preflight-worker"],
            # Gate 1 uses explicit one-shot demand, so a broken interpreter
            # cannot create an automatic restart loop before Python imports.
            # QueueDirectories recovery is introduced only after feasibility.
            "ThrottleInterval": 10,
            "LimitLoadToSessionType": "Aqua",
            "StandardOutPath": str(directory / "host.log"),
            "StandardErrorPath": str(directory / "host.log")}


def register(config):
    domain = f"gui/{os.getuid()}"
    result = subprocess.run(["/bin/launchctl", "bootstrap", domain, config["plist"]],
                            capture_output=True, text=True, timeout=3)
    if result.returncode:
        existing = subprocess.run(["/bin/launchctl", "print", domain + "/" + LABEL],
                                  capture_output=True, text=True, timeout=1)
        if existing.returncode or config["launcher"] not in existing.stdout:
            raise RuntimeError("macOS did not register the test job; no security settings were changed")


def enable_registered(directory, config):
    # Fail closed if policy denies registration. Hooks must not collect events
    # for a worker that was never registered successfully.
    try:
        register(config)
    except (OSError, subprocess.SubprocessError, RuntimeError) as error:
        atomic(directory / "activation-error.json", {"message": str(error), "at": time.time()})
        raise
    with gate(directory):
        latest = read(directory / "mac-preflight.json", {})
        if latest.get("generation") != config["generation"] or not latest.get("registering"):
            raise RuntimeError("The test changed while registering; retry setup")
        latest["enabled"] = True
        latest["registering"] = False
        atomic(directory / "mac-preflight.json", latest)
    (directory / "activation-error.json").unlink(missing_ok=True)


def accepted(config, now):
    return config.get("marker") == MARKER and config.get("enabled") and now < config.get("expires", 0)


def enqueue_signal(directory, signal):
    """Gate test ingress before SQLite, atomically with stop and expiry."""
    from .inbox import enqueue
    with gate(directory):
        config = read(directory / "mac-preflight.json", {})
        if not accepted(config, time.time()):
            return False
        enqueue(directory, signal)
    wake(directory)
    return True


def wake(directory):
    """A transient native kickstart; no readiness or hardware wait in hooks."""
    try:
        with gate(directory):
            config = read(directory / "mac-preflight.json", {})
            now = time.time()
            if not accepted(config, now):
                return False
            failures = [t for t in config.get("starts", []) if now - t < RETRY_WINDOW]
            if len(failures) >= 3:
                return False
        # Setup/arm registers this bounded candidate; kickstart without -k
        # never terminates an already-running instance. There is deliberately
        # no auto-retry of a broken executable in this feasibility gate.
        with (directory / "activation.log").open("ab") as log:
            subprocess.Popen(["/bin/launchctl", "kickstart", f"gui/{os.getuid()}/{LABEL}"],
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             start_new_session=True)
        return True
    except (OSError, ValueError):
        return False


def open_page(directory):
    from .desktop import control
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        info = control(directory, "ping")
        if info:
            url = f"http://127.0.0.1:{info['port']}/connections#manage={info['management']}"
            subprocess.run(["/usr/bin/open", "-b", "com.google.Chrome", url], check=True)
            return info
        time.sleep(.2)
    error = read(directory / "activation-error.json", {})
    raise RuntimeError(error.get("message", f"Test host did not start; see {directory / 'host.log'}"))


def setup(expected_hash=None):
    uv = supported()
    directory, root = profile(), install_root()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    launcher, version = provision(root, uv, expected_hash)
    # Outside ~/Library/LaunchAgents: nothing is registered automatically at
    # login, including after a crash or a power interruption.
    plist = root / "activation.plist"
    from .installation import atomic as replace
    replace(plist, plistlib.dumps(job(directory, launcher)), 0o600)
    previous = read(directory / "mac-preflight.json", {})
    if previous.get("marker") == MARKER:
        stop_worker(directory)
    from .hooks import config_path
    with gate(directory):
        config = {"marker": MARKER, "enabled": False, "expires": time.time() + DURATION,
                  "launcher": str(launcher), "plist": str(plist), "version": version, "starts": [],
                  "generation": uuid.uuid4().hex, "started_at": time.time(), "registering": True,
                  "hook_paths": {s: str(config_path(s)) for s in ("claude", "codex")}}
        atomic(directory / "mac-preflight.json", config)
    enable_registered(directory, config)
    wake(directory)
    info = open_page(directory)
    if not launchd_matches(config, info["pid"]):
        stop_worker(directory)
        raise RuntimeError("The running process could not be verified against the registered launchd job")
    print("\nAgent Pets managed-Mac feasibility test is running through launchd.")
    print("This isolated candidate stops after 15 minutes. It does not update firmware.")
    print("In Connections, connect the agents, connect USB, and optionally Go wireless.")
    print("Close Terminal and the browser; send real prompts in both coding agents.")
    print("Then test sleep/wake. Use agent-pets mac-preflight status for local diagnostics.")
    print(f"Runtime PID: {info['pid']}; profile: {directory}")


def worker(directory):
    """Run the actual companion directly under launchd, not a detached child."""
    config_path = directory / "mac-preflight.json"
    with gate(directory):
        config = read(config_path, {})
        now = time.time()
        attempts = [t for t in config.get("starts", []) if now - t < RETRY_WINDOW]
        if not accepted(config, now) or len(attempts) >= 3:
            return
        attempts.append(now)
        config["starts"] = attempts
        atomic(config_path, config)
    from .desktop import control
    ready = threading.Event()
    done = threading.Event()
    started = time.monotonic()
    generation = config["generation"]
    # Default SIGALRM disposition is a kernel-enforced final cap, including
    # a native extension stuck with the GIL. Try graceful shutdown 10s earlier.
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.setitimer(signal.ITIMER_REAL, min(20, max(1, config["expires"] - time.time())))

    def monitor():
        while not done.wait(.5):
            if control(directory, "ping") and not ready.is_set():
                signal.setitimer(signal.ITIMER_REAL, min(DURATION, max(1, config["expires"] - time.time())))
                ready.set()
            if not ready.is_set() and time.monotonic() - started > 20:
                os._exit(70)  # A fresh hook may retry, bounded by the budget.
            if time.time() >= config["expires"] - 10:
                with gate(directory):
                    latest = read(config_path, {})
                    if latest.get("generation") == generation:
                        latest["enabled"] = False
                        latest["exit_reason"] = "15-minute feasibility window ended"
                        atomic(config_path, latest)
                os.kill(os.getpid(), signal.SIGTERM)
                return
            if ready.is_set() and time.monotonic() - started >= 120:
                with gate(directory):
                    latest = read(config_path, {})
                    if latest.get("generation") == generation and latest.get("starts"):
                        latest["starts"] = []
                        atomic(config_path, latest)

    def terminate(_signal, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, terminate)
    watcher = threading.Thread(target=monitor, name="preflight-deadline", daemon=True)
    watcher.start()
    atomic(directory / "runtime.json", {"pid": os.getpid(), "python": sys.executable,
            "ppid": os.getppid(), "generation": generation,
            "version": config["version"], "expires": config["expires"]})
    restore_hook_paths(config)
    try:
        from .cli import main
        sys.argv = [sys.argv[0], "--state-dir", str(directory), "serve", "--port", "0"]
        main()
    finally:
        done.set()
        signal.setitimer(signal.ITIMER_REAL, 0)


def restore_hook_paths(config):
    paths = config.get("hook_paths", {})
    for source, variable in (("codex", "CODEX_HOME"), ("claude", "CLAUDE_CONFIG_DIR")):
        if source in paths:
            os.environ[variable] = str(Path(paths[source]).parent)


def launchd_matches(config, pid):
    result = subprocess.run(["/bin/launchctl", "print", f"gui/{os.getuid()}/{LABEL}"],
                            capture_output=True, text=True, timeout=2)
    return result.returncode == 0 and config["launcher"] in result.stdout and bool(
        re.search(r"(?m)^\s*pid = " + re.escape(str(pid)) + r"\s*$", result.stdout))


def stop_worker(directory):
    from .desktop import control
    with gate(directory):
        config = read(directory / "mac-preflight.json", {})
        config["enabled"] = False
        config["registering"] = False
        atomic(directory / "mac-preflight.json", config)
    if control(directory, "ping"):
        control(directory, "stop")
    # bootout is scoped to the recorded launcher, never to an arbitrary PID.
    existing = subprocess.run(["/bin/launchctl", "print", f"gui/{os.getuid()}/{LABEL}"],
                              capture_output=True, text=True, timeout=2)
    if existing.returncode == 0 and config.get("launcher", "\0") in existing.stdout:
        subprocess.run(["/bin/launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], check=True, timeout=10)
    deadline = time.monotonic() + 10
    import fcntl
    while True:
        released = False
        with (directory / "host.lock").open("a+b") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(stream, fcntl.LOCK_UN)
                released = True
            except BlockingIOError:
                pass
        if released and not control(directory, "ping"):
            break
        if time.monotonic() >= deadline:
            raise RuntimeError("The test worker is still stopping; the new test was not armed")
        time.sleep(.1)


def record_ack(directory, kind):
    if not (directory / "mac-preflight.json").exists():
        return
    config = read(directory / "mac-preflight.json", {})
    generation = config.get("generation")
    report = read(directory / "transport-evidence.json", {})
    if report.get("generation") != generation:
        report = {"generation": generation, "transports": {}}
    now = time.time()
    old = report["transports"].get(kind, {})
    if now - old.get("last_ack", 0) < 10:
        return
    report["transports"][kind] = {"first_ack": old.get("first_ack", now), "last_ack": now}
    atomic(directory / "transport-evidence.json", report)


def record_events(directory, events):
    config = read(directory / "mac-preflight.json", {})
    current = {source: {k: event[k] for k in ("time", "kind") if k in event}
               for source, event in events.items() if source in {"claude", "codex"}
               and event.get("time", 0) >= config.get("started_at", 0)}
    report = {"generation": config.get("generation"), "events": current}
    if report != read(directory / "agent-evidence.json", {}):
        atomic(directory / "agent-evidence.json", report)


def remove_hooks(directory):
    """Only remove our commands that name this isolated feasibility profile."""
    from .adapters import SOURCES
    from .hooks import configure
    for source in SOURCES:
        configure(source, directory, remove=True)


def command(action):
    if sys.platform != "darwin":
        raise RuntimeError("This candidate is for macOS")
    directory = profile()
    config_path = directory / "mac-preflight.json"
    config = read(config_path, {})
    if config.get("marker") != MARKER and action != "remove":
        raise RuntimeError("No Python preflight is installed")
    restore_hook_paths(config)
    from .desktop import control
    if action == "status":
        info = control(directory, "ping")
        runtime = read(directory / "runtime.json", {})
        if runtime.get("generation") != config.get("generation"):
            runtime = {}
        def evidence(name, key):
            report = read(directory / name, {})
            return report.get(key, {}) if report.get("generation") == config.get("generation") else {}
        state = {}
        if info:
            import http.client
            connection = http.client.HTTPConnection("127.0.0.1", info["port"], timeout=2)
            try:
                connection.request("GET", "/v1/connections")
                state = json.loads(connection.getresponse().read())
            finally:
                connection.close()
        print(json.dumps({"candidate": config["version"], "running": bool(info),
            "enabled": bool(accepted(config, time.time())), "expires": config["expires"], "runtime": runtime,
            "verified_launchd": bool(info and runtime.get("pid") == info["pid"] and launchd_matches(config, info["pid"])),
            "acknowledged_transports": evidence("transport-evidence.json", "transports"),
            "observed_agent_events": evidence("agent-evidence.json", "events"),
            "device": state.get("device"), "agents": state.get("agents"),
            "activation_error": read(directory / "activation-error.json"),
            "log": str(directory / "host.log")}, indent=2))
        return
    if action == "open":
        if not wake(directory):
            raise RuntimeError("Preflight has expired or stopped; rerun setup --preflight")
        open_page(directory)
        return
    stop_worker(directory)
    if action == "remove":
        remove_hooks(directory)
        root = install_root()
        if root.exists():
            if read(root / "installation.json", {}).get("marker") != MARKER:
                raise RuntimeError("Refusing to remove an unrecognized runtime directory")
            shutil.rmtree(root)
        print("Preflight disabled; only its own hooks and demand job were removed. Test data is retained.")
    elif action == "arm":
        with gate(directory):
            config = read(config_path, {})
            config.update(enabled=False, expires=time.time() + DURATION, starts=[],
                          generation=uuid.uuid4().hex, started_at=time.time(), registering=True)
            atomic(config_path, config)
        enable_registered(directory, config)
        print("Armed for 15 minutes. Close Terminal and send an agent prompt to test hook activation.")
    else:
        print("Preflight stopped and automatic wake disabled.")
