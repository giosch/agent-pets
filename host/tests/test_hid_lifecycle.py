"""Darwin discovery ownership and cancellation across companion threads."""
import asyncio
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from agent_pets_habitat import hid_display as hid
from agent_pets_habitat.companion import Companion
from agent_pets_habitat.model import Habitat


def test_cold_mac_import_is_refused_on_an_executor_thread():
    with patch.object(hid.sys, 'platform', 'darwin'), patch.dict(sys.modules):
        sys.modules.pop('hid', None)
        async def run():
            with pytest.raises(OSError, match='main thread'):
                await asyncio.to_thread(hid.load_hid)
        asyncio.run(run())


def test_usb_only_start_can_enable_wireless_without_importing_on_executor(tmp_path):
    imported, enumerated = [], []
    real_import = hid.importlib.import_module
    native = SimpleNamespace(enumerate=lambda *_: enumerated.append(threading.current_thread()) or [])
    def import_module(name):
        if name != 'hid':return real_import(name)
        if name not in sys.modules:imported.append(threading.current_thread())
        sys.modules['hid'] = native
        return native
    # Start on USB without wireless. Later enable it in the same process, as the
    # first Go Wireless does. No main-loop discovery tick is needed until then.
    controller = Companion(Habitat(None), tmp_path)
    ready = threading.Event()
    def find_usb():ready.set();return None
    controller.find_usb = find_usb
    with patch.object(hid.sys, 'platform', 'darwin'), patch.dict(sys.modules), \
         patch.object(hid.importlib, 'import_module', side_effect=import_module):
        sys.modules.pop('hid', None)
        controller.start()
        try:
            assert ready.wait(2)
            assert not imported
            async def discover():return await controller.hid_discovery.find()
            pending = asyncio.run_coroutine_threadsafe(discover(), controller.loop)
            deadline = time.monotonic() + 2
            while not pending.done() and time.monotonic() < deadline:
                controller.poll_native();time.sleep(.01)
            assert pending.result(2) == []
            assert imported == [threading.main_thread()]
            assert enumerated == [threading.main_thread()]
            # [] must not trigger native enumeration again on the executor.
            async def open_empty():return await asyncio.to_thread(hid.HidDisplay.open, None, None, [])
            assert asyncio.run(open_empty()) is None
            assert enumerated == [threading.main_thread()]
        finally:
            controller.close()
    assert not controller.thread.is_alive()


def test_close_releases_pending_main_thread_discovery():
    discovery = hid.MacHidDiscovery()
    queued, finished = threading.Event(), threading.Event()
    async def request():
        task = asyncio.create_task(discovery.find())
        await asyncio.sleep(0)
        queued.set()
        with pytest.raises(asyncio.CancelledError):await task
    def run():
        asyncio.run(request());finished.set()
    worker = threading.Thread(target=run)
    worker.start();assert queued.wait(2)
    discovery.close();worker.join(2)
    assert finished.is_set() and not worker.is_alive()
    with patch.object(hid, 'load_hid') as load:
        discovery.poll();load.assert_not_called()


def test_cancelled_discovery_does_not_load_native_library():
    discovery = hid.MacHidDiscovery()
    async def run():
        task = asyncio.create_task(discovery.find())
        await asyncio.sleep(0);task.cancel()
        with pytest.raises(asyncio.CancelledError):await task
    asyncio.run(run())
    with patch.object(hid, 'load_hid') as load:
        discovery.poll();load.assert_not_called()


def test_companion_close_does_not_wait_for_pending_discovery(tmp_path):
    controller = Companion(Habitat(None), tmp_path)
    controller.saved = {'unit':'ABCDEF123456', 'wireless':True}
    controller.find_usb = lambda: None
    with patch.object(hid.sys, 'platform', 'darwin'), patch.object(hid, 'load_hid') as load:
        controller.start()
        try:
            deadline = time.monotonic() + 2
            while controller.hid_discovery.requests.empty() and time.monotonic() < deadline:
                time.sleep(.01)
            assert not controller.hid_discovery.requests.empty()
        finally:
            controller.close()
        load.assert_not_called()
    assert not controller.thread.is_alive()
