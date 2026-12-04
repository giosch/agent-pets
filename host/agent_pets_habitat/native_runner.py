"""Installed beside current-release. Uses only the base interpreter and stdlib."""
import json
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager


def windows_worker_job():
    """Keep the Windows venv redirector and its child in the runner's lifetime."""
    import ctypes
    from ctypes import wintypes as w
    class Limits(ctypes.Structure):
        _fields_ = [("process_time",ctypes.c_int64),("job_time",ctypes.c_int64),("flags",w.DWORD),
                    ("minimum",ctypes.c_size_t),("maximum",ctypes.c_size_t),("active",w.DWORD),
                    ("affinity",ctypes.c_size_t),("priority",w.DWORD),("scheduling",w.DWORD)]
    class Extended(ctypes.Structure):
        _fields_ = [("basic",Limits),("io",ctypes.c_uint64*6),("memory",ctypes.c_size_t*4)]
    kernel = ctypes.WinDLL("kernel32",use_last_error=True)
    kernel.CreateJobObjectW.restype = w.HANDLE
    job = w.HANDLE(kernel.CreateJobObjectW(None,None))
    limits = Extended()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not kernel.SetInformationJobObject(job,9,ctypes.byref(limits),ctypes.sizeof(limits)):
        raise ctypes.WinError(ctypes.get_last_error())
    if not kernel.AssignProcessToJobObject(job,w.HANDLE(-1)):
        raise ctypes.WinError(ctypes.get_last_error())
    # The non-inheritable handle is intentionally held until this runner exits.
    return job


def interpreter(root):
    version = (root / "current-release").read_text().strip()
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?", version):
        raise ValueError("Invalid selected companion version")
    return root / "releases" / version / "venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


@contextmanager
def supervisor_lock(directory, generation):
    with (directory / ("runner." + generation + ".lock")).open("a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def supervise(root, directory, generation):
    if not re.fullmatch("[0-9a-f]{32}", generation):
        raise ValueError("Invalid demand generation")
    token = directory / "wake" / generation / "run"
    counter = directory / "starts" / generation
    tripped = directory / "tripped" / generation
    job = windows_worker_job() if os.name == "nt" else None
    for folder in (counter.parent, tripped.parent, directory / "backlog"):
        folder.mkdir(exist_ok=True, mode=0o700)
    while token.is_file():
        settings = json.loads((directory / "demand.json").read_text(encoding="utf-8"))
        if (settings.get("generation") != generation or not settings.get("enabled") or
                settings.get("paused") or settings.get("activation") != "ready"):
            return
        now = time.time()
        try:
            starts = [s for s in json.loads(counter.read_text()) if now - s < 300]
        except FileNotFoundError:
            starts = []
        if len(starts) >= 3 or tripped.exists():
            tripped.write_text(str(now))
            if token.exists():
                os.replace(token, directory / "backlog" / generation)
            return
        if starts and now - starts[-1] < 10:
            time.sleep(min(1, 10 - (now - starts[-1])))
            continue
        staged = counter.with_suffix(".tmp")
        staged.write_text(json.dumps([*starts, now]))
        os.replace(staged, counter)
        fd, attempt = tempfile.mkstemp(prefix=f"attempt.{generation}.", dir=directory)
        os.close(fd)
        ready = Path(attempt + ".ready")
        try:
            with (directory / "host.log").open("ab") as log:
                cmd = [interpreter(root), "-I", "-m", "agent_pets_habitat.cli", "--state-dir",
                       directory, "demand-worker", "--attempt", attempt]
                with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as worker:
                    deadline = time.monotonic() + 20
                    while worker.poll() is None and not ready.exists():
                        if time.monotonic() >= deadline:
                            if job:
                                # Queue a successor before terminating the entire
                                # startup attempt, including a stuck redirector.
                                import ctypes
                                owner = hashlib.sha256(os.fsencode(str(directory))).hexdigest()[:12]
                                task = f"agent-pets-{owner}-{generation}"
                                try:
                                    subprocess.run([Path(os.environ["SystemRoot"])/"System32/schtasks.exe",
                                                    "/Run","/TN",task],capture_output=True,timeout=2,
                                                   creationflags=subprocess.CREATE_NO_WINDOW)
                                finally:
                                    ctypes.windll.kernel32.TerminateJobObject(job,70)
                            worker.kill()
                            break
                        time.sleep(.05)
                    worker.wait()
        except OSError as error:
            with (directory / "host.log").open("a", encoding="utf-8") as log:
                print(error, file=log)
        finally:
            ready.unlink(missing_ok=True)
            Path(attempt).unlink(missing_ok=True)


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    if Path(__file__).name == "demand-runner":
        directory, generation = Path(sys.argv[1]), sys.argv[2]
        if not re.fullmatch("[0-9a-f]{32}", generation):
            raise ValueError("Invalid demand generation")
        with supervisor_lock(directory, generation):
            supervise(root, directory, generation)
    else:
        if os.name == "nt":
            # Keep hooks and maintenance in the stable base process. A
            # release's venv launcher cannot be removed while it is running.
            import runpy
            import site
            site.addsitedir(str(interpreter(root).parents[1] / "Lib/site-packages"))
            runpy.run_module("agent_pets_habitat.cli", run_name="__main__", alter_sys=True)
        else:
            cli = [str(interpreter(root)), "-I", "-m", "agent_pets_habitat.cli", *sys.argv[1:]]
            os.execv(cli[0], cli)
