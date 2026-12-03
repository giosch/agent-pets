"""Real macOS HID discovery followed by executor teardown and natural exit."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
import threading
import time


def child():
    from agent_pets_habitat.hid_display import MacHidDiscovery, HidDisplay
    from agent_pets_habitat.device_display import hid_call
    discovery = MacHidDiscovery()
    errors = []
    async def run():
        for _ in range(3):
            await discovery.find()  # Real filtered native enumeration; no mock.
            # Exercise the executor, but never open an attached physical device.
            assert await hid_call(HidDisplay.open, None, None, []) is None
    def request():
        try:asyncio.run(run())
        except BaseException as error:errors.append(error)
    worker = threading.Thread(target=request)
    worker.start()
    deadline = time.monotonic() + 15
    while worker.is_alive() and time.monotonic() < deadline:
        discovery.poll();worker.join(.01)
    discovery.close();worker.join(2)
    assert not worker.is_alive(), 'HID discovery/executor did not stop'
    if errors:raise errors[0]
    # Return naturally: bypassing finalizers with os._exit would hide this bug.


if __name__ == '__main__':
    assert sys.platform == 'darwin'
    if '--child' in sys.argv:
        child()
    else:
        for _ in range(5):
            subprocess.run([sys.executable, __file__, '--child'], check=True, timeout=25)
        import hid
        Path('hid-lifecycle-ci.json').write_text(json.dumps({
            'python':sys.version, 'hidapi':hid.__version__, 'native_library':hid.version_str(),
            'fresh_processes':5, 'enumerations_per_process':3,
            'natural_exit_after_executor_teardown':True,
            'physical_device_handoff':'requires manual Mac acceptance',
        }, indent=2))
