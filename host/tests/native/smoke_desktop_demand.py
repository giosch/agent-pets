"""Exercise an installed Windows/Ubuntu wheel in a disposable profile and native job."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

from agent_pets_habitat import control, demand, installer
from agent_pets_habitat.hooks import config_path, expected_handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    args = parser.parse_args()
    digest = hashlib.sha256(args.wheel.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory(prefix="Agent Pets é ' $ % ") as home:
        # Only the test process and its descendants see these paths. The OS
        # task uses absolute arguments and restores the hook paths from disk.
        for key in ("HOME", "USERPROFILE", "LOCALAPPDATA", "XDG_DATA_HOME"):
            os.environ[key] = home
        os.environ["CODEX_HOME"] = str(Path(home) / "codex")
        os.environ["CLAUDE_CONFIG_DIR"] = str(Path(home) / "claude")
        state = installer.profile()
        cli = [sys.executable, "-I", "-m", "agent_pets_habitat.cli"]
        def run(*args):
            subprocess.run([*cli, *args], check=True, timeout=100)
        try:
            run("setup", "--no-open", "--sha256", digest)
            run("--state-dir", str(state), "install-hooks", "both")
            run("pause")
            if control.control(state, "ping"):
                raise RuntimeError("Paused worker is still running")
            run("resume")
            until = time.monotonic() + 30
            while not control.control(state, "ping"):
                if time.monotonic() >= until:
                    raise TimeoutError("Resume did not start a worker")
                time.sleep(.1)
            # End only the explicit settings hold; let the production idle
            # grace and final locked exit run to completion.
            with demand.gate(state):
                settings = demand.config(state)
                settings["hold_until"] = 0
                demand.atomic(state / "demand.json", settings)
            until = time.monotonic() + 85
            while control.control(state, "ping") or demand.marker(state, settings).exists():
                if time.monotonic() >= until:
                    raise TimeoutError("Worker did not reach intentional rest")
                time.sleep(.25)
            for source in ("codex", "claude"):
                groups = json.loads(config_path(source).read_bytes())["hooks"]["UserPromptSubmit"]
                hook, = [h for group in groups for h in group["hooks"] if h == expected_handler(source, state)]
                if source == "claude":
                    argv = [hook["command"], *hook["args"]]
                elif os.name == "nt":
                    argv = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", hook["commandWindows"]]
                else:
                    argv = ["/bin/sh", "-c", hook["command"]]
                subprocess.run(argv, input=json.dumps({"hook_event_name":"UserPromptSubmit",
                               "session_id":source + "-smoke"}).encode(), check=True, timeout=hook["timeout"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            until = time.monotonic() + 25
            while time.monotonic() < until:
                running = control.control(state, "ping")
                if running:
                    with urllib.request.urlopen(f"http://127.0.0.1:{running['port']}/v1/snapshot", timeout=2) as reply:
                        if {s["id"] for s in json.load(reply)["sessions"]} == {"codex:codex-smoke", "claude:claude-smoke"}:
                            print("Native cold activation and both installed hook commands passed.")
                            return
                time.sleep(.1)
            raise RuntimeError("Cold-started worker did not replay both hook events")
        finally:
            if demand.config(state).get("enabled"):
                run("uninstall")


if __name__ == "__main__":
    main()
