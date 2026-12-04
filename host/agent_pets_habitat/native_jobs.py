"""Triggerless Windows tasks and per-login Ubuntu path units."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET

from .storage import atomic


def job_name(settings):
    generation = settings["generation"]
    if not re.fullmatch("[0-9a-f]{32}", generation):
        raise ValueError("Invalid demand generation")
    owner = hashlib.sha256(os.fsencode(settings["directory"])).hexdigest()[:12]
    return f"agent-pets-{owner}-{generation}"


def arguments(settings):
    return ["-I", settings["runner"], settings["directory"], settings["generation"]]


def windows_xml(settings, user):
    root = ET.Element("Task", version="1.2", xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task")
    owner = ET.SubElement(ET.SubElement(root, "Principals"), "Principal", id="Owner")
    ET.SubElement(owner, "UserId").text = user
    ET.SubElement(owner, "LogonType").text = "InteractiveToken"
    ET.SubElement(owner, "RunLevel").text = "LeastPrivilege"
    options = ET.SubElement(root, "Settings")
    for key, value in (("MultipleInstancesPolicy", "Queue"), ("DisallowStartIfOnBatteries", "false"),
                       ("StopIfGoingOnBatteries", "false"), ("AllowStartOnDemand", "true"),
                       ("ExecutionTimeLimit", "PT0S")):
        ET.SubElement(options, key).text = value
    action = ET.SubElement(ET.SubElement(root, "Actions", Context="Owner"), "Exec")
    ET.SubElement(action, "Command").text = settings["job_python"]
    ET.SubElement(action, "Arguments").text = subprocess.list2cmdline(arguments(settings))
    return ET.tostring(root, encoding="utf-16", xml_declaration=True)


def task_command(*args, timeout=5, **kwargs):
    exe = Path(os.environ["SystemRoot"]) / "System32/schtasks.exe"
    return subprocess.run([exe, *args], stdin=subprocess.DEVNULL, capture_output=True,
                          creationflags=subprocess.CREATE_NO_WINDOW, timeout=timeout, **kwargs)


def windows_task(settings, *, remove=False):
    name = job_name(settings)
    path = Path(settings["runner"]).parent / (name + ".xml")
    receipt = path.with_suffix(".registered")
    if not remove and receipt.exists():
        if task_command("/Run", "/TN", name, timeout=1).returncode == 0:
            return
    # schtasks /Query /XML transcodes Unicode paths to the console code page.
    # Verify an existing action through the Unicode scheduler API.
    env = {**os.environ, "AGENT_PETS_TASK_NAME": name, "AGENT_PETS_TASK_EXE": settings["job_python"],
           "AGENT_PETS_TASK_ARGS": subprocess.list2cmdline(arguments(settings)),
           "AGENT_PETS_TASK_XML": str(path), "AGENT_PETS_REMOVE": str(int(remove))}
    if not remove:
        import csv
        account = subprocess.check_output(["whoami.exe", "/user", "/fo", "csv", "/nh"],
                                          timeout=2, creationflags=subprocess.CREATE_NO_WINDOW)
        sid = next(csv.reader([account.decode("oem").strip()]))[-1]
        if not re.fullmatch(r"S-1-(?:\d+-)+\d+", sid):
            raise RuntimeError("Cannot identify the Windows task owner")
        atomic(path, windows_xml(settings, sid))
    script = """
$ErrorActionPreference='Stop'
$scheduler=New-Object -ComObject Schedule.Service
$scheduler.Connect()
$folder=$scheduler.GetFolder('\\')
try {$task=$folder.GetTask($env:AGENT_PETS_TASK_NAME)}
catch {
    if ($_.Exception.GetBaseException().HResult -ne -2147024894) {throw}
    if ($env:AGENT_PETS_REMOVE -eq '1') {exit 0}
    $xml=[IO.File]::ReadAllText($env:AGENT_PETS_TASK_XML)
    $task=$folder.RegisterTask($env:AGENT_PETS_TASK_NAME,$xml,2,$null,$null,3,$null)
}
$action=$task.Definition.Actions.Item(1)
if ($action.Path -ne $env:AGENT_PETS_TASK_EXE -or $action.Arguments -cne $env:AGENT_PETS_TASK_ARGS) {
    throw 'Another action owns this scheduled task'
}
if ($env:AGENT_PETS_REMOVE -eq '1') {$folder.DeleteTask($env:AGENT_PETS_TASK_NAME,0)}
"""
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            env=env, capture_output=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError("Windows Task Scheduler: " + result.stderr.decode("oem", errors="replace").strip())
    if remove:
        receipt.unlink(missing_ok=True)
        path.unlink(missing_ok=True)
        return
    receipt.touch()
    task_command("/Run", "/TN", name, timeout=1, check=True)


def unit_argument(value):
    if any(ord(c) < 32 for c in value):
        raise ValueError("Unsupported control character in systemd unit path")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"'


def linux_units(settings):
    name = job_name(settings)
    token = Path(settings["directory"]) / "wake" / settings["generation"] / "run"
    command = " ".join(map(unit_argument, [settings["job_python"], *arguments(settings)]))
    session = "PartOf=graphical-session.target\nRequisite=graphical-session.target\nAfter=graphical-session.target\n"
    return {name + ".service": "[Unit]\nDescription=Agent Pets companion\n" + session +
            "[Service]\nType=exec\nExecStart=" + command + "\n",
            # The default Before=paths.target orders path units *before*
            # graphical login. This unit is armed only after that login.
            name + ".path": "[Unit]\nDescription=Agent Pets demand\nDefaultDependencies=no\n"
            "Conflicts=shutdown.target\nBefore=shutdown.target\n" + session + "[Path]\nPathExists=" +
            str(token).replace("%", "%%") + "\n"}


def linux_job(settings, *, remove=False):
    name = job_name(settings)
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    units = Path(runtime) / "systemd/user"
    ctl = ["systemctl", "--user"]
    expected = linux_units(settings)
    if remove and not any((units / filename).exists() for filename in expected):
        return
    units.mkdir(parents=True, exist_ok=True, mode=0o700)
    for filename, body in expected.items():
        path = units / filename
        if path.exists() and path.read_bytes() != body.encode():
            raise RuntimeError(f"Another unit owns {path}")
    if remove:
        for suffix in (".path", ".service"):
            if (units / (name + suffix)).exists():
                subprocess.run([*ctl, "stop", name + suffix], check=True, capture_output=True, timeout=10)
        for filename in expected:
            (units / filename).unlink(missing_ok=True)
        subprocess.run([*ctl, "daemon-reload"], check=True, timeout=5)
        return
    if all((units / filename).exists() for filename in expected):
        if subprocess.run([*ctl, "is-active", "--quiet", name + ".path"], timeout=1).returncode == 0:
            return
    for filename, body in expected.items():
        atomic(units / filename, body.encode(), 0o600)
    subprocess.run([*ctl, "daemon-reload"], check=True, timeout=5)
    subprocess.run([*ctl, "start", "--no-block", name + ".path"], check=True, timeout=2)


def activate(settings, *, remove=False):
    if settings["backend"] == "windows":
        windows_task(settings, remove=remove)
    else:
        linux_job(settings, remove=remove)
