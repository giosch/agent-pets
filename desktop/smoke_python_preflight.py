"""CI: actual native imports, persistent venv and launchd worker; no device claim."""
import json
from pathlib import Path
import subprocess
import time

from agent_pets_habitat import mac_preflight as pre
from agent_pets_habitat.desktop import control


def wait_without_browser(directory):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        info = control(directory, "ping")
        if info:
            return info
        time.sleep(.2)
    raise RuntimeError("The actual launchd worker did not become ready")


pre.open_page = wait_without_browser  # Only skip opening Chrome on the CI account.
try:
    pre.setup()
    config = pre.read(pre.profile() / "mac-preflight.json")
    info = control(pre.profile(), "ping")
    assert info and pre.launchd_matches(config, info["pid"])
    runtime = pre.read(pre.profile() / "runtime.json")
    assert Path(runtime["python"]).is_relative_to(pre.install_root())
    subprocess.run([runtime["python"], "-c", "import serial, bleak, hid; import CoreBluetooth"], check=True)
    report = {"native_imports": True, "launchd_pid_verified": True,
              "python": runtime["python"], "hardware_and_tcc": "not tested on CI"}
    Path("preflight-ci.json").write_text(json.dumps(report, indent=2))
finally:
    pre.command("remove")
