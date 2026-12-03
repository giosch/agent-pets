"""Install the real gift DMG on a disposable macOS account, without devices."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time
import urllib.request


def main(package):
    if sys.platform != "darwin":
        raise SystemExit("This smoke test requires macOS")
    with tempfile.TemporaryDirectory(prefix="pet-gift-test-") as temp:
        home=Path(temp)
        env={**os.environ,"HOME":temp,"AGENT_PETS_HOME":str(home/"state"),
             "CODEX_HOME":str(home/"codex"),"CLAUDE_CONFIG_DIR":str(home/"claude")}
        mount=home/"disk"; mount.mkdir()
        def run(*args):
            return subprocess.run(list(map(str,args)),env=env,check=True,timeout=60)
        run("hdiutil","attach","-quiet","-nobrowse","-mountpoint",mount,Path(package).resolve())
        try:
            run(mount/"Install Agent Pets.app/Contents/MacOS/install","--no-open")
        finally:
            run("hdiutil","detach","-quiet",mount)
        app=home/"Applications/Agent Pets Habitat.app"
        info=plistlib.loads((app/"Contents/Info.plist").read_bytes())
        assert info["CFBundleIdentifier"]=="io.agentpets.desktop"
        assert info["NSBluetoothAlwaysUsageDescription"]
        run("codesign","--verify","--deep","--strict",app)
        stable=home/"Library/Application Support/AgentPetsDesktop/agent-pets"
        run(stable,"self-test")
        run(stable,"install-hooks","both")
        for profile in (home/"claude/settings.json",home/"codex/hooks.json"):
            assert str(stable) in profile.read_text()
        run(stable,"launch","--background")
        connection=home/"state/connection.json"
        assert connection.exists()
        details=json.loads(connection.read_text())
        with urllib.request.urlopen(f'http://127.0.0.1:{details["port"]}/v1/connections',timeout=5) as response:
            status=json.load(response)
        firmware=app/"Contents/Frameworks/agent_pets_habitat/firmware/release.json"
        assert status["device"]["available_firmware"]==json.loads(firmware.read_text())["version"]
        channel=app/"Contents/Frameworks/agent_pets_habitat/release_channel.json"
        assert json.loads(channel.read_text())["channel"]=="gift"
        token="a"*32
        checked=subprocess.run([str(stable),"hook","claude"],input=json.dumps({"habitat_check":token}).encode(),
                               capture_output=True,env=env,check=True,timeout=10)
        assert token.encode() in checked.stderr, "Packaged hook must retain its command-line stdio"
        # Stop and exercise the real long-lived LaunchAgent entry directly.
        run(stable,"stop")
        for _ in range(100):
            if not connection.exists(): break
            time.sleep(.1)
        executable=app/"Contents/MacOS/habitat-runtime"
        child=subprocess.Popen([str(executable),"--state-dir",str(home/"state"),"serve"],env=env)
        try:
            for _ in range(100):
                if connection.exists(): break
                if child.poll() is not None: raise RuntimeError("Login runtime exited early")
                time.sleep(.1)
            assert connection.exists()
            run(stable,"stop")
            child.wait(timeout=15)
        finally:
            if child.poll() is None:
                child.terminate(); child.wait(timeout=10)
        run(stable,"uninstall-desktop")
        assert not app.exists()


if __name__=="__main__":
    main(sys.argv[1])
