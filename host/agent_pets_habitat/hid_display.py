"""Vendor-defined Agent Pets HID reports, shared across desktop OSes."""
import struct
import json
import importlib
import os
import sys
import time
import asyncio
from concurrent.futures import Future
from queue import Empty, Queue
import threading

from .bluetooth_display import RecordRejected, packet

VENDOR_ID = 0x303A
PRODUCT_ID = 0xA937
USAGE_PAGE = 0xFF00
USAGE = 1
DATA_REPORT = 1
CAPABILITY_REPORT = 2
TRANSFER_REPORT = 3
REPORT_BYTES = 63
CHUNK_BYTES = 54


def load_hid():
    # Cython hidapi's Linux wheels ship separate libusb and hidraw modules.
    # Bluetooth devices require hidraw; libusb cannot enumerate them.
    module = "hidraw" if sys.platform == "linux" else "hid"
    # Import initializes the Darwin manager on the current CFRunLoop. An
    # executor's run loop dies before hidapi's interpreter-exit finalizer does.
    if sys.platform == "darwin" and module not in sys.modules and threading.current_thread() is not threading.main_thread():
        raise OSError("Initialize macOS HID discovery on the main thread")
    try:
        return importlib.import_module(module)
    except ImportError as error:
        raise OSError('Install HID support with pip install "hidapi>=0.15,<0.16"'
                      + (" (Linux requires the hidraw module)" if module == "hidraw" else "")) from error


class MacHidDiscovery:
    """Queue only discovery onto the live main CFRunLoop; device I/O stays async."""

    def __init__(self):
        self.requests = Queue()
        self.lock = threading.Lock()
        self.closed = False

    async def find(self, serial=None):
        future = Future()
        with self.lock:
            if self.closed:
                raise asyncio.CancelledError
            self.requests.put((future, serial))
        return await asyncio.wrap_future(future)

    def poll(self):
        if threading.current_thread() is not threading.main_thread():
            return  # The gift HTTP server runs elsewhere; its worker owns this.
        while True:
            try:
                future, serial = self.requests.get_nowait()
            except Empty:
                return
            if not future.set_running_or_notify_cancel():
                continue
            try:
                future.set_result(candidates(load_hid(), serial))
            except Exception as error:
                future.set_exception(error)

    def close(self):
        with self.lock:
            self.closed = True
            while True:
                try:
                    future, _ = self.requests.get_nowait()
                except Empty:
                    return
                future.cancel()


def fragments(record, sequence):
    payload = packet(record, sequence).removesuffix(b"\n")
    for offset in range(0, len(payload), CHUNK_BYTES):
        chunk = payload[offset:offset + CHUNK_BYTES]
        flags = (1 if offset == 0 else 0) | (2 if offset + len(chunk) == len(payload) else 0)
        header = struct.pack("<BBIHB", 0xC1, flags, sequence, offset, len(chunk))
        yield header + chunk + bytes(CHUNK_BYTES - len(chunk))


def decode_capabilities(report):
    data = bytes(report)
    # HIDAPI backends/bindings can retain or strip the numbered-report prefix.
    if data[:1] == bytes([CAPABILITY_REPORT]):
        data = data[1:]
    if len(data) not in (16, 63) or data[:4] != b"APH1" or data[4:8] != bytes([1, 63, 0, 16]):
        raise ValueError("Incompatible Agent Pets HID protocol")
    return data[8], struct.unpack_from("<I", data, 9)[0]


def decode_ack(report):
    data = bytes(report)
    if data[:1] == bytes([DATA_REPORT]):
        data = data[1:]
    if len(data) != 8 or data[0] != 0xC1 or data[6] != 1:
        return None
    return data[1], struct.unpack_from("<I", data, 2)[0]


def capability_unit(report):
    decode_capabilities(report)
    data = bytes(report)
    if data[:1] == bytes([CAPABILITY_REPORT]):
        data = data[1:]
    if data[16:20] != b"APU1":
        return None
    unit = data[20:32].decode("ascii")
    return unit.upper() if len(unit) == 12 and all(c in "0123456789abcdefABCDEF" for c in unit) else None


def candidates(hid, serial=None):
    devices = []
    for device in hid.enumerate(VENDOR_ID, PRODUCT_ID):
        # Linux metadata may omit usage, but no keyboard collections are defined.
        if device.get("usage_page") not in (None, 0, USAGE_PAGE) or device.get("usage") not in (None, 0, USAGE):
            continue
        if serial and device.get("serial_number") != serial:
            continue
        devices.append(device)
    return devices


class HidDisplay:
    kind = "HID"

    def __init__(self, device, info):
        self.device = device
        self.info = info
        self.name = info.get("product_string") or "Agent Pets"
        self.connected = True

    @classmethod
    def open(cls, serial=None, unit=None, matches=None):
        hid = load_hid()
        if matches is None:
            matches = candidates(hid, serial)
        if not matches:
            return None
        if unit is None and len(matches) > 1:
            raise ValueError("Multiple HID Agent Pets; select one with --serial")
        for info in matches:
            if sys.platform == "linux" and os.path.exists(info["path"]) and not os.access(info["path"], os.R_OK | os.W_OK):
                raise PermissionError(f"Bluetooth HID access denied for {os.fsdecode(info['path'])}. Check the pet's 70-agent-pets-hid.rules active-seat permission.")
            device = hid.device()
            try:
                device.open_path(info["path"])
                report = device.get_feature_report(CAPABILITY_REPORT, 64)
                decode_capabilities(report)
                if unit is not None and capability_unit(report) != unit.upper():
                    device.close()
                    continue
                return cls(device, info)
            except BaseException:
                device.close()
                raise
        return None

    def send(self, record, sequence):
        try:
            for fragment in fragments(record, sequence):
                # Feature Set_Report maps to acknowledged ATT writes on HOGP.
                # This avoids Windows hid_write's unacknowledged-output path.
                data = bytes([TRANSFER_REPORT]) + fragment
                if self.device.send_feature_report(data) != len(data):
                    raise OSError("Incomplete HID report write")
            deadline = time.monotonic() + 5
            next_status = time.monotonic() + .2
            while time.monotonic() < deadline:
                reply = decode_ack(self.device.read(9, timeout_ms=50))
                if reply is None or reply[1] != sequence:
                    if time.monotonic() < next_status:
                        continue
                    # Same application ACK is readable even if a native HID
                    # stack loses a notification or delays Input subscription.
                    reply = decode_capabilities(self.device.get_feature_report(CAPABILITY_REPORT, 64))
                    next_status = time.monotonic() + .2
                if reply[1] == sequence:
                    if reply[0]:
                        raise RecordRejected("HID display rejected the snapshot")
                    return
            raise TimeoutError("HID display did not acknowledge the snapshot")
        except RecordRejected:
            # A rejected heartbeat requests a full snapshot on the same link.
            if "hb" not in json.loads(record):
                self.connected = False
            raise
        except (OSError, ValueError):
            self.connected = False
            raise

    def close(self):
        self.connected = False
        self.device.close()
