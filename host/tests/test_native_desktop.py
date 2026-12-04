import os
import shutil
import subprocess
import sys
from xml.etree import ElementTree as ET

import pytest

from agent_pets_habitat import demand, native_jobs
from agent_pets_habitat.adapters import Signal
from agent_pets_habitat.native_host import file_lock


def settings(directory):
    return {"marker":demand.MARKER, "directory":str(directory), "runner":str(directory/"runner"),
            "generation":"a"*32, "job_python":sys.executable, "enabled":True, "activation":"ready",
            "backend":"windows", "registered_epoch":"login", "registered_awake":95}


def test_native_lock_contends_and_releases(tmp_path):
    path = tmp_path / "host.lock"
    with file_lock(path):
        with pytest.raises(BlockingIOError), file_lock(path, blocking=False):
            pytest.fail("A second writer obtained the same lock")
    with file_lock(path, blocking=False):
        pass


def test_windows_task_runs_on_battery_only_on_demand(tmp_path):
    task = ET.fromstring(native_jobs.windows_xml(settings(tmp_path), "S-1-5-21-123"))
    assert task.find("{*}Triggers") is None
    expected = {"LogonType":"InteractiveToken","RunLevel":"LeastPrivilege","MultipleInstancesPolicy":"Queue",
                "DisallowStartIfOnBatteries":"false","StopIfGoingOnBatteries":"false","ExecutionTimeLimit":"PT0S"}
    assert all(task.findtext(".//{*}"+key) == value for key, value in expected.items())


def test_cold_windows_hook_inside_registration_lease_wakes_worker(tmp_path, monkeypatch):
    value = settings(tmp_path)
    demand.atomic(tmp_path/"demand.json",value)
    monkeypatch.setattr(demand, "login_epoch", lambda **_: "login")
    monkeypatch.setattr(demand, "awake_time", lambda: 100)
    wakes = []
    monkeypatch.setattr(demand, "activate", lambda *args: wakes.append(args))
    for session in ("first","second"):
        assert demand.enqueue_signal(tmp_path, Signal("codex",session,"prompt"))
    assert len(wakes) == 1


@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("systemd-analyze"), reason="Linux systemd tools required")
def test_generated_systemd_user_units_parse(tmp_path):
    directory = tmp_path / "A user's 100% pet"
    directory.mkdir()
    files = native_jobs.linux_units(settings(directory))
    for name, body in files.items():
        (tmp_path/name).write_text(body)
        assert "[Install]" not in body and "graphical-session.target" in body
    env = {**os.environ, "XDG_RUNTIME_DIR":str(tmp_path)}
    subprocess.run(["systemd-analyze","--user","--man=no","verify",*(tmp_path/name for name in files)],
                   env=env, check=True, timeout=15)
