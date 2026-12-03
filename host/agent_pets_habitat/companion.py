"""One host-owned display connection and an offline, app-only firmware updater."""
import asyncio
import base64
from contextlib import suppress
import hashlib
import json
from pathlib import Path
from queue import Empty, Queue
import secrets
import sys
import threading
import time

from agent_pets_daemon.session_store import write_json_atomic
from .serial_display import DisplayState, DisplayUpdates, is_software_cdc, is_web_setup_port, port_unit

BOARD = "es3c35p"
SERIAL_UUID = "00002a25-0000-1000-8000-00805f9b34fb"
FIRMWARE = Path(__file__).with_name("firmware")


def firmware_payload(folder=FIRMWARE):
    manifest = json.loads((folder / "release.json").read_text())
    if manifest.get("board") != BOARD or manifest.get("file") != "firmware.bin":
        raise ValueError("Invalid display firmware package")
    data = (folder / "firmware.bin").read_bytes()
    if len(data) != manifest["size"] or hashlib.sha256(data).hexdigest() != manifest["sha256"]:
        raise ValueError("Display firmware is incomplete or corrupt")
    if len(data) < 368 or data[0] != 0xe9 or data[288:296] != b"APGIFT1\0":
        raise ValueError("Display firmware has no product identity")
    fields = [data[i:i+24].split(b"\0", 1)[0].decode("ascii") for i in (296, 320, 344)]
    if fields != [manifest["board"], manifest["layout"], manifest["version"]]:
        raise ValueError("Display firmware identity does not match the manifest")
    return manifest, data


class USBLink:
    kind = "USB"

    def __init__(self, port, software_cdc=True):
        import serial
        self.device = serial.Serial(port=None, baudrate=115200, timeout=.1, write_timeout=2)
        # TinyUSB gates device replies on DTR; hardware Serial/JTAG must not
        # receive the reset line sequence used by flashing tools.
        self.device.dtr = software_cdc
        self.device.rts = software_cdc
        self.device.port = port
        try:
            self.device.open()
            self.info = self.command({"type": "device_info"}, "device_info")
            if self.info.get("board") != BOARD or self.info.get("protocol") != 1 or not self.info.get("unit"):
                raise ValueError("Incompatible display")
        except BaseException:
            self.close()
            raise

    def command(self, record, event, timeout=2, expected_offset=None):
        wire = json.dumps(record, separators=(",", ":")).encode() + b"\n"
        if len(wire) > 4096 or self.device.write(wire) != len(wire):
            raise OSError("Incomplete USB command")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            raw = self.device.readline(4096)
            try:
                reply = json.loads(raw)
            except (ValueError, UnicodeError):
                continue
            if reply.get("event") != event:
                continue
            if "transfer" in record and reply.get("transfer") != record["transfer"]:
                continue
            if expected_offset is not None and reply.get("ok") is not False and reply.get("offset") != expected_offset:
                continue  # Ignore delayed duplicate ACKs from the prior chunk.
            if reply.get("ok") is False:
                raise ValueError(reply.get("error") or "Display rejected command")
            return reply
        raise TimeoutError("Display did not acknowledge the command")

    async def send(self, record, sequence):
        from .bluetooth_display import RecordRejected
        try:
            self.command(json.loads(record), "snapshot_applied")
        except TimeoutError:
            # Old heartbeat implementations need a fresh complete snapshot.
            if "hb" in json.loads(record):
                raise RecordRejected("Heartbeat needs resynchronization")
            raise

    def close(self):
        self.device.close()


def transfer_firmware(link, manifest, data, stop, progress):
    """Never erase data/bootloader or select a firmware slot from the PC."""
    if link.info["board"] != manifest["board"] or link.info["layout"] != manifest["layout"]:
        raise ValueError("This firmware belongs to a different display layout")
    transfer = secrets.token_hex(16)
    started = False
    try:
        link.command({"type": "fw_begin", "transfer": transfer,
                      **{k: manifest[k] for k in ("board", "layout", "version", "size", "sha256")}}, "fw_begin")
        started = True
        for offset in range(0, len(data), 1024):
            if stop.is_set():
                raise OSError("Update cancelled; reconnect USB and retry")
            chunk = data[offset:offset+1024]
            record = {"type": "fw_chunk", "transfer": transfer, "offset": offset,
                      "data": base64.b64encode(chunk).decode("ascii")}
            for attempt in range(3):
                try:
                    ack = link.command(record, "fw_chunk", expected_offset=offset+len(chunk))
                    if ack.get("offset") != offset + len(chunk):
                        raise ValueError("Unexpected firmware acknowledgement")
                    break
                except TimeoutError:
                    if attempt == 2:
                        raise
            progress(round(100 * (offset + len(chunk)) / len(data)))
        # A lost final ACK is resolved by identifying the rebooted display.
        with suppress(TimeoutError, OSError):
            link.command({"type": "fw_finish", "transfer": transfer}, "fw_finish")
    except BaseException:
        if started:
            with suppress(Exception):
                link.command({"type": "fw_abort", "transfer": transfer}, "fw_abort", timeout=1)
        raise


class Companion:
    def __init__(self, habitat, directory):
        self.habitat, self.directory = habitat, directory
        self.stop_event = threading.Event()
        self.actions = Queue()
        self.lock = threading.Lock()
        self.status = {"state": "disconnected", "message": "Connect your pet with USB to get started", "transport": None}
        self.saved_path = directory / "display.json"
        try:
            self.saved = json.loads(self.saved_path.read_text())
        except (OSError, ValueError):
            self.saved = {}
        self.thread = None
        self.pending_update = None
        self.wireless_until = 0
        self.loop = self.task = None
        self.allow_probe = False
        self.web_setup_present = False
        self.intentional_rest = False
        self.hid_discovery = None

    def snapshot(self):
        with self.lock:
            result = dict(self.status)
        try:
            manifest, _ = firmware_payload()
            result["available_firmware"] = manifest["version"]
            different = result.get("firmware") != manifest["version"] or result.get("build") != manifest.get("build")
            result["can_update"] = (result.get("transport") == "USB" and different and result["state"] == "connected"
                                    and result.get("capabilities", {}).get("web_setup") != 1)
        except (OSError, ValueError, KeyError):
            result["can_update"] = False
        return result

    def set_status(self, **fields):
        with self.lock:
            self.status.update(fields)

    def start(self):
        if sys.platform == "darwin":
            from .hid_display import MacHidDiscovery
            self.hid_discovery = MacHidDiscovery()
        def worker():
            try:
                asyncio.run(self.run())
            except asyncio.CancelledError:
                pass
        self.thread = threading.Thread(target=worker, name="pet-connection", daemon=True)
        self.thread.start()

    def poll_native(self):
        if self.hid_discovery:
            self.hid_discovery.poll()

    def close(self, *, intentional=False):
        self.intentional_rest = intentional
        self.stop_event.set()
        if self.hid_discovery:
            self.hid_discovery.close()
        if self.loop and self.task and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.task.cancel)
        if self.thread:
            self.thread.join(timeout=15)
            if self.thread.is_alive():
                raise RuntimeError("The display connection is still stopping")

    def request(self, action):
        if action == "find":
            self.allow_probe = True
            return
        state = self.snapshot()
        if state["state"] == "updating":
            raise ValueError("Wait for the display update to finish")
        if action in {"update", "pair"} and state.get("transport") != "USB":
            raise ValueError("Connect your pet with a USB data cable first")
        if action == "update" and state.get("capabilities", {}).get("web_setup") == 1:
            raise ValueError("On your pet, open Settings → Web setup, then update at pets.giosch.com")
        if action == "finish" and state["state"] != "connected":
            raise ValueError("Connect your pet before finishing setup")
        self.actions.put(action)

    def find_usb(self):
        from serial.tools.list_ports import comports
        approved = self.allow_probe
        self.allow_probe = False
        ports = list(comports())
        unit = self.saved.get("unit")
        self.web_setup_present = any(is_web_setup_port(p) and (not unit or port_unit(p) == unit)
                                     for p in ports)
        candidates = [p for p in ports if p.vid == 0x303A and not is_web_setup_port(p) and
                      not (unit and port_unit(p) and port_unit(p) != unit) and
                      ((p.product or "").strip() == "Agent Pets" or
                       (unit and port_unit(p) == unit) or
                       (approved and getattr(p, "pid", None) == 0x1001 and port_unit(p)))]
        if not unit and candidates:
            self.web_setup_present = False  # A different unbound pet must not pause this live candidate.
        if not self.saved.get("unit") and len(candidates) > 1:
            raise ValueError("Connect only the pet you want to set up")
        for port in candidates:
            try:
                link = USBLink(port.device, software_cdc=is_software_cdc(port))
            except (OSError, ValueError, TimeoutError):
                continue
            if link.info.get("usb_role", "live") != "live" or (unit and link.info["unit"] != unit):
                link.close()
                continue
            return link
        return None

    async def bluetooth(self):
        unit = self.saved.get("unit")
        if not unit or not self.saved.get("wireless"):
            return None, None
        from .hid_display import HidDisplay
        from .device_display import hid_call, gatt_connection
        try:
            matches = await self.hid_discovery.find() if self.hid_discovery else None
            hid = await hid_call(HidDisplay.open, None, unit, matches)
            if hid:
                return hid, None
        except (OSError, ValueError):
            pass
        # UUID is only a CoreBluetooth discovery hint; DIS unit identity is checked
        # before encrypted writes (and therefore before enrolling another pet).
        from bleak import BleakScanner
        from .bluetooth_display import SERVICE_UUID
        if sys.platform in {"win32", "linux"}:
            from .bluetooth_display import paired_devices
            discoveries = [paired_devices]
        else:
            from .mac_bluetooth import connected_devices
            discoveries = [lambda: connected_devices(SERVICE_UUID),
                           lambda: BleakScanner.discover(timeout=2, service_uuids=[SERVICE_UUID])]
        for discover in discoveries:
            devices = await discover()
            if sys.platform in {"win32", "linux"}:
                devices = [d for d in devices if (d.name or "").startswith("Agent Pets") or d.address == self.saved.get("bluetooth_address")]
            devices.sort(key=lambda d: d.address != self.saved.get("bluetooth_address"))
            for device in devices:
                if self.stop_event.is_set():
                    return None, None
                context = gatt_connection(device, expected_unit=unit, timeout=8)
                try:
                    link = await context.__aenter__()
                except Exception:
                    continue
                self.saved["bluetooth_address"] = device.address
                write_json_atomic(self.saved_path, self.saved)
                return link, context
        return None, None

    async def run(self):
        self.loop, self.task = asyncio.get_running_loop(), asyncio.current_task()
        from .device_display import send_record, hid_call
        from .bluetooth_display import RecordRejected
        messages = self.habitat.subscribe()
        link = context = None
        state = DisplayState()
        updates = DisplayUpdates()
        sequence = secrets.randbits(32)
        next_probe = 0

        async def disconnect():
            nonlocal link, context, updates, messages
            old_link, old_context = link, context
            link = context = None
            updates = DisplayUpdates()
            self.habitat.unsubscribe(messages)
            messages = self.habitat.subscribe()
            state.apply(self.habitat.snapshot())
            if old_context:
                await old_context.__aexit__(None, None, None)
            elif old_link:
                if old_link.kind == "HID":
                    await hid_call(old_link.close)
                else:
                    old_link.close()

        try:
            while not self.stop_event.is_set():
                try:
                    now = time.monotonic()
                    # The backend drops slow subscribers instead of blocking hooks.
                    # A long firmware transfer or OS discovery can fill the queue.
                    with self.habitat.lock:
                        subscribed = messages in self.habitat.listeners
                    if not subscribed:
                        messages = self.habitat.subscribe()
                    while True:
                        try:
                            state.apply(messages.get_nowait())
                        except Empty:
                            break
                    action = None
                    with suppress(Empty):
                        action = self.actions.get_nowait()
                    if action:
                        if not link or (action != "finish" and link.kind != "USB"):
                            raise ValueError("Reconnect USB and try again")
                        if action == "update":
                            manifest, data = firmware_payload()
                            self.set_status(state="updating", message="Updating your pet. Keep USB connected.", progress=0)
                            transfer_firmware(link, manifest, data, self.stop_event,
                                              lambda p: self.set_status(progress=p))
                            self.pending_update = (link.info["unit"], manifest["version"], manifest.get("build"), time.monotonic()+45)
                            await disconnect()
                            next_probe = time.monotonic()+1
                            self.set_status(state="restarting", transport=None, message="Waiting for your pet to restart")
                            continue
                        if action == "pair":
                            link.command({"type": "ble_pair"}, "ble_pair")
                            self.saved["wireless"] = True
                            write_json_atomic(self.saved_path, self.saved)
                            self.wireless_until = now+120
                            await disconnect()
                            self.set_status(state="pairing", transport=None, message="Choose Agent Pets in your Mac’s Bluetooth settings")
                        elif action == "finish":
                            if link.kind == "USB":
                                link.command({"type": "setup_complete"}, "setup_complete")
                            else:
                                sequence = sequence % 0xffffffff+1
                                await send_record(link, b'{"version":1,"type":"setup_complete"}', sequence)
                            (self.directory / "setup-complete").touch()
                            await disconnect()
                    if now >= next_probe:
                        next_probe = now+2
                        if (not link or link.kind != "USB") and now >= self.wireless_until:
                            usb = self.find_usb()
                            if self.web_setup_present and link:
                                await disconnect()
                            if usb:
                                try:
                                    await disconnect()
                                except BaseException:
                                    usb.close()
                                    raise
                                link = usb
                                self.saved.update(unit=link.info["unit"], name="Agent Pets")
                                if "capabilities" in link.info:
                                    self.saved["capabilities"] = link.info["capabilities"]
                                write_json_atomic(self.saved_path, self.saved)
                        if not link and not self.pending_update and not self.web_setup_present:
                            link, context = await self.bluetooth()
                        if not link and self.web_setup_present:
                            self.set_status(state="web_setup", transport=None,
                                            message="Web setup is open. Finish at pets.giosch.com to reconnect.")
                        if link:
                            info = link.info if link.kind == "USB" else {"unit": self.saved["unit"]}
                            message = "Connected by USB" if link.kind == "USB" else "Connected by Bluetooth"
                            if self.pending_update and link.kind == "USB":
                                unit, version, build, deadline = self.pending_update
                                if info["unit"] != unit or info.get("firmware") != version or info.get("build") != build:
                                    await disconnect()
                                    if time.monotonic() > deadline:
                                        self.pending_update = None
                                        raise ValueError("The expected firmware did not start; previous firmware may have been restored")
                                    await asyncio.sleep(.2)
                                    continue
                                self.pending_update = None
                                message = "Display updated successfully"
                            self.set_status(state="connected", transport=link.kind, message=message, **info)
                    if self.pending_update and now > self.pending_update[3]:
                        self.pending_update = None
                        raise TimeoutError("Could not confirm the update. Connect USB and check the display.")
                    if link:
                        record = updates.next_record(state, now)
                        if record:
                            sequence = sequence % 0xffffffff+1
                            try:
                                if link.kind == "USB":
                                    await link.send(record, sequence)
                                else:
                                    await send_record(link, record, sequence)
                                updates.accepted(state)
                                if (self.directory / "mac-preflight.json").is_file():
                                    from .mac_preflight import record_ack
                                    with suppress(OSError):
                                        record_ack(self.directory, link.kind)
                            except RecordRejected:
                                if not updates.resync_after_rejection():
                                    raise
                    await asyncio.sleep(.1)
                except asyncio.CancelledError:
                    raise
                except Exception as error:
                    with suppress(Exception):
                        await disconnect()
                    self.set_status(state="disconnected", transport=None, message=str(error) or "Reconnect your pet")
                    await asyncio.sleep(1)
        finally:
            if self.intentional_rest and link:
                capabilities=link.info.get("capabilities",{}) if link.kind=="USB" else self.saved.get("capabilities",{})
                if capabilities.get("intentional_rest")==1:
                    with suppress(Exception):
                        sequence=sequence%0xffffffff+1
                        record=b'{"type":"intentional_rest","version":1}'
                        if link.kind=="USB":await link.send(record,sequence)
                        else:await asyncio.wait_for(send_record(link,record,sequence),3)
            with suppress(Exception):
                await disconnect()
            self.habitat.unsubscribe(messages)
