import hashlib
import json
from pathlib import Path
import struct
import threading
from unittest.mock import patch

import pytest
from agent_pets_habitat.companion import USBLink, Companion, firmware_payload


def image():
    return b'\xe9' + bytes(287) + struct.pack('8s24s24s24s',b'APGIFT1',b'es3c35p',b'ab4m-v1',b'0.2.0') + bytes(1800)


def payload(folder):
    data=image()
    manifest={'file':'firmware.bin','board':'es3c35p','layout':'ab4m-v1','version':'0.2.0','build':'test',
              'size':len(data),'sha256':hashlib.sha256(data).hexdigest()}
    (folder/'firmware.bin').write_bytes(data)
    (folder/'release.json').write_text(json.dumps(manifest))
    return manifest,data


def test_corrupt_or_other_product_is_never_transferred(tmp_path):
    manifest,data=payload(tmp_path)
    assert firmware_payload(tmp_path)==(manifest,data)
    (tmp_path/'firmware.bin').write_bytes(data+b'bad')
    with pytest.raises(ValueError,match='corrupt'):
        firmware_payload(tmp_path)
    (tmp_path/'firmware.bin').write_bytes(data)
    manifest['layout']='ab3m-v1'
    (tmp_path/'release.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match='identity'):
        firmware_payload(tmp_path)



@pytest.mark.parametrize('native',[True,False])
def test_software_cdc_asserts_control_lines_before_open(native):
    class Serial:
        def open(self):
            assert self.dtr is native and self.rts is native
        def write(self,data):return len(data)
        def readline(self,size):return b'{"event":"device_info","board":"es3c35p","protocol":1,"unit":"ABCDEF123456"}'
        def close(self):pass
    with patch('serial.Serial',return_value=Serial()):
        link=USBLink('TEST',software_cdc=native)
        assert link.info['unit']=='ABCDEF123456'
        link.close()


def test_controller_cancels_pending_bluetooth_and_unsubscribes(tmp_path):
    import asyncio
    import agent_pets_habitat.device_display  # Keep cold imports outside the cancellation deadline.
    from agent_pets_habitat.model import Habitat
    habitat=Habitat(None);controller=Companion(habitat,tmp_path)
    entered=threading.Event()
    async def stalled():
        entered.set();await asyncio.sleep(60)
    controller.find_usb=lambda:None
    controller.bluetooth=stalled
    controller.start()
    try:
        assert entered.wait(10), controller.snapshot()
    finally:
        controller.close()
    assert not controller.thread.is_alive()
    assert not habitat.listeners


def test_wireless_is_not_opened_before_explicit_setup(tmp_path):
    import asyncio
    controller=Companion(None,tmp_path)
    controller.saved={'unit':'ABCDEF123456'}
    with patch('agent_pets_habitat.hid_display.HidDisplay.open') as opened:
        assert asyncio.run(controller.bluetooth())==(None,None)
        opened.assert_not_called()


def test_unrelated_espressif_board_is_not_probed(tmp_path):
    from types import SimpleNamespace
    controller=Companion(None,tmp_path)
    unrelated=SimpleNamespace(vid=0x303a,product='USB JTAG/serial debug unit',serial_number='other',device='COM9')
    with patch('serial.tools.list_ports.comports',return_value=[unrelated]),patch('agent_pets_habitat.companion.USBLink') as probe:
        assert controller.find_usb() is None
        probe.assert_not_called()


def test_windows_explicit_find_preserves_tinyusb_control_lines(tmp_path):
    from types import SimpleNamespace
    controller=Companion(None,tmp_path)
    port=SimpleNamespace(vid=0x303a,pid=0x1001,product=None,serial_number='ECD61B3B2B88',device='COM6')
    with patch('serial.tools.list_ports.comports',return_value=[port]),patch('agent_pets_habitat.companion.USBLink') as probe:
        assert controller.find_usb() is None
        probe.assert_not_called()
        controller.request('find')
        controller.find_usb()
        probe.assert_called_once_with('COM6',software_cdc=True)


@pytest.mark.parametrize('product,serial',[
    ('Agent Pets Web Setup','ECD61B3B2B88'),
    ('Agent Pets','ECD61B3B2B88-WEB'),
    (None,'ecd61b3b2b88-web'),
    (None,'ecd61b3b2b88web'),
])
@pytest.mark.parametrize('pinned',[False,True])
@pytest.mark.parametrize('find',[False,True])
def test_web_port_is_never_opened_even_when_pinned_or_explicitly_found(tmp_path,product,serial,pinned,find):
    from types import SimpleNamespace
    controller=Companion(None,tmp_path)
    if pinned: controller.saved={'unit':'ECD61B3B2B88'}
    controller.allow_probe=find
    port=SimpleNamespace(vid=0x303a,pid=0x1001,product=product,serial_number=serial,device='COM6')
    with patch('serial.tools.list_ports.comports',return_value=[port]),patch('agent_pets_habitat.companion.USBLink') as probe:
        assert controller.find_usb() is None
        assert controller.web_setup_present
        probe.assert_not_called()


def test_enumeration_race_to_web_role_closes_before_adopting(tmp_path):
    from types import SimpleNamespace
    controller=Companion(None,tmp_path)
    port=SimpleNamespace(vid=0x303a,pid=0x1001,product='Agent Pets',serial_number='ECD61B3B2B88',device='COM6')
    with patch('serial.tools.list_ports.comports',return_value=[port]),patch('agent_pets_habitat.companion.USBLink') as probe:
        probe.return_value.info={'unit':'ECD61B3B2B88','usb_role':'web'}
        assert controller.find_usb() is None
        probe.return_value.close.assert_called_once()


def test_unbound_pet_requires_unambiguous_selection_across_roles(tmp_path):
    from types import SimpleNamespace
    controller=Companion(None,tmp_path)
    ports=[SimpleNamespace(vid=0x303a,pid=0x1001,product='Agent Pets',serial_number='ECD61B3B2B88',device='COM6'),
           SimpleNamespace(vid=0x303a,pid=0x1001,product='Agent Pets Web Setup',serial_number='AAAAAAAAAAAA-WEB',device='COM7')]
    with patch('serial.tools.list_ports.comports',return_value=ports),patch('agent_pets_habitat.companion.USBLink') as probe:
        with pytest.raises(ValueError, match="only the pet"):
            controller.find_usb()
        probe.assert_not_called()
        controller.saved["unit"] = "ECD61B3B2B88"
        probe.return_value.info = {"unit": controller.saved["unit"]}
        assert controller.find_usb() is probe.return_value
        probe.assert_called_once_with('COM6',software_cdc=True)


def test_manual_serial_reopen_checks_fresh_role_descriptor():
    from types import SimpleNamespace
    from agent_pets_habitat.serial_display import assert_live_port
    live=SimpleNamespace(device='COM6',product='Agent Pets',serial_number='ECD61B3B2B88')
    web=SimpleNamespace(device='COM6',product=None,serial_number='ECD61B3B2B88-WEB')
    with patch('serial.tools.list_ports.comports',side_effect=[[live],[web]]):
        assert_live_port('COM6')
        with pytest.raises(ValueError,match='Web setup'): assert_live_port('COM6')


def test_hid_identity_uses_feature_unit_instead_of_os_bluetooth_mac():
    from types import SimpleNamespace
    from agent_pets_habitat.hid_display import HidDisplay
    def report(unit):
        return b'\x02APH1\x01\x3f\x00\x10'+bytes(8)+b'APU1'+unit.encode()+bytes(31)
    closed=[]
    class Device:
        def open_path(self,path):self.path=path
        def get_feature_report(self,*args):return report('AAAAAAAAAAAA' if self.path==b'other' else 'ECD61B3B2B88')
        def close(self):closed.append(self.path)
    entries=[{'path':b'other','serial_number':'other-os-id'},
             {'path':b'pet','serial_number':'ecd61b3b2b89'}]
    backend=SimpleNamespace(enumerate=lambda *args:entries,device=Device)
    with patch('agent_pets_habitat.hid_display.load_hid',return_value=backend):
        link=HidDisplay.open(unit='ECD61B3B2B88')
        assert link.device.path==b'pet'
        assert closed==[b'other']
        link.close()


def test_macos_retrieves_connected_pet_with_its_original_central_manager():
    import asyncio,sys
    from types import SimpleNamespace
    from agent_pets_habitat.mac_bluetooth import connected_devices
    peripheral=SimpleNamespace(identifier=lambda:SimpleNamespace(UUIDString=lambda:'peripheral-uuid'),name=lambda:'Agent Pets')
    requested=[]
    class Manager:
        def __init__(self):self.central_manager=self
        async def wait_until_ready(self):pass
        def retrieveConnectedPeripheralsWithServices_(self,services):
            requested.extend(services);return [peripheral]
    modules={'CoreBluetooth':SimpleNamespace(CBUUID=SimpleNamespace(UUIDWithString_=lambda value:value)),
             'bleak.backends.corebluetooth.CentralManagerDelegate':SimpleNamespace(CentralManagerDelegate=Manager)}
    with patch.dict(sys.modules,modules):
        devices=asyncio.run(connected_devices('test-service'))
    assert requested==['test-service']
    assert devices[0].address=='peripheral-uuid'
    assert devices[0].details[0] is peripheral
    assert isinstance(devices[0].details[1],Manager)






def test_usb_bluetooth_handoff_recovers_a_dropped_subscription(tmp_path):
    import asyncio
    import time
    from agent_pets_habitat.model import Habitat
    from agent_pets_habitat.adapters import Signal
    habitat=Habitat(None)
    controller=Companion(habitat,tmp_path)
    plugged=threading.Event();plugged.set()
    sent=[];closed=[]
    class Display:
        info={'unit':'ABCDEF123456','board':'es3c35p','layout':'ab4m-v1','firmware':'0.1.0','build':'test'}
        def __init__(self,kind):self.kind=kind
        async def send(self,record,sequence):
            if self.kind=='USB' and not plugged.is_set():raise OSError('unplugged')
            sent.append((self.kind,json.loads(record)))
        def close(self):closed.append(self.kind)
    async def wireless():return Display('GATT'),None
    controller.find_usb=lambda:Display('USB') if plugged.is_set() else None
    controller.bluetooth=wireless
    def until(check):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            if check():return
            time.sleep(.02)
        pytest.fail(str(controller.snapshot()))
    controller.start()
    try:
        until(lambda:controller.snapshot()['transport']=='USB')
        plugged.clear()
        until(lambda:controller.snapshot()['transport']=='GATT')
        # Simulate the event bus dropping an overflowing slow subscriber.
        with habitat.lock:
            habitat.listeners.clear()
        habitat.apply(Signal('claude','fresh','open'))
        until(lambda:any(kind=='GATT' and any(s['id']=='claude:fresh' for s in record.get('sessions',[])) for kind,record in sent))
        plugged.set()
        until(lambda:controller.snapshot()['transport']=='USB')
    finally:
        controller.close()
    assert 'USB' in closed and 'GATT' in closed
    assert not habitat.listeners


@pytest.mark.asyncio
@pytest.mark.parametrize('kind', ['USB', 'HID', 'GATT'])
@pytest.mark.parametrize('intentional', [True, False])
@pytest.mark.parametrize('supported', [True, False])
async def test_rest_is_acknowledged_before_handle_close_only_on_intentional_exit(tmp_path, kind, intentional, supported):
    import asyncio
    from agent_pets_habitat.model import Habitat
    habitat = Habitat(None)
    controller = Companion(habitat, tmp_path)
    capabilities = {'intentional_rest': int(supported)}
    controller.saved = {'unit': 'ABCDEF123456', 'capabilities': capabilities}
    sent = asyncio.Event()
    operations = []
    class Display:
        info = {'unit': 'ABCDEF123456', 'capabilities': capabilities}
        async def send(self, record, sequence):
            message = json.loads(record)
            await asyncio.sleep(0)  # Simulate the transport waiting for its ACK.
            operations.append(message.get('type', 'heartbeat'))
            sent.set()
        def close(self):
            operations.append('closed')
    link = Display()
    link.kind = kind
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    link.client = SimpleNamespace(write_gatt_char=AsyncMock())
    controller.find_usb = lambda: link if kind == 'USB' else None
    async def wireless(): return link, None
    async def send_record(display, record, sequence): await display.send(record, sequence)
    controller.bluetooth = wireless
    with patch('agent_pets_habitat.device_display.send_record', new=send_record):
        task = asyncio.create_task(controller.run())
        try:
            await asyncio.wait_for(sent.wait(), 3)
        finally:
            controller.intentional_rest = intentional
            controller.stop_event.set()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, 3)
    assert operations[-1] == 'closed'
    assert ('intentional_rest' in operations) == (intentional and supported)
    if intentional and supported:
        assert operations[-2:] == ['intentional_rest', 'closed']
    assert not habitat.listeners


@pytest.mark.asyncio
async def test_gatt_rest_resynchronizes_an_interrupted_mtu23_record(tmp_path):
    import asyncio
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from agent_pets_habitat.adapters import Signal
    from agent_pets_habitat.model import Habitat
    from agent_pets_habitat.device_display import GattDisplay
    habitat = Habitat(None)
    controller = Companion(habitat, tmp_path)
    controller.saved = {'unit': 'ABCDEF123456', 'capabilities': {'intentional_rest': 1}}
    first, partial = asyncio.Event(), asyncio.Event()
    records, operations = [], []
    class Client:
        mtu_size = 23
        def __init__(self): self.pending = bytearray()
        async def write_gatt_char(self, uuid, data, response):
            assert response and len(data) <= 20
            self.pending.extend(data)
            if len(records) == 1 and data != b'\n' and not partial.is_set():
                partial.set()
                await asyncio.Future()  # Cancel a write after its bytes reached the pet.
            if data.endswith(b'\n'):
                raw = bytes(self.pending); self.pending.clear()
                try: message = json.loads(raw)
                except ValueError:
                    operations.append('discarded-prefix')
                    display.acks.put_nowait(struct.pack('<BI', 1, 0))
                    return
                records.append(message)
                operations.append(message['type'] + '-ack')
                display.acks.put_nowait(struct.pack('<BI', 0, message['tx']))
                first.set()
    display = GattDisplay(Client(), SimpleNamespace(name='Agent Pets'))
    @asynccontextmanager
    async def connected():
        try: yield display
        finally: operations.append('closed')
    async def wireless():
        context = connected()
        return await context.__aenter__(), context
    controller.find_usb = lambda: None
    controller.bluetooth = wireless
    task = asyncio.create_task(controller.run())
    try:
        await asyncio.wait_for(first.wait(), 3)
        habitat.apply(Signal('codex', 'new-chat', 'prompt'))
        await asyncio.wait_for(partial.wait(), 3)
    finally:
        controller.intentional_rest = True
        controller.stop_event.set()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 4)
    assert operations[-3:] == ['discarded-prefix', 'intentional_rest-ack', 'closed']
    assert records[-1]['type'] == 'intentional_rest' and records[-1]['tx'] != records[0]['tx']
    assert not habitat.listeners


@pytest.mark.asyncio
async def test_late_close_callback_does_not_cancel_graceful_rest(tmp_path):
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from agent_pets_habitat.model import Habitat
    habitat = Habitat(None)
    controller = Companion(habitat, tmp_path)
    controller.saved = {'unit': 'ABCDEF123456', 'capabilities': {'intentional_rest': 1}}
    operations = []
    original_sleep = asyncio.sleep
    async def sleep(delay):
        if delay != .1: await original_sleep(delay)
    class Display:
        kind = 'GATT'
        client = SimpleNamespace(write_gatt_char=AsyncMock())
        async def send(self, record, sequence):
            message = json.loads(record)
            if message['type'] == 'intentional_rest':
                await original_sleep(0)  # Queued cancel runs during graceful cleanup.
            else:
                controller.close(intentional=True)  # Queue cancellation, but let stop win first.
            operations.append(message['type'])
        def close(self): operations.append('closed')
    display = Display()
    async def wireless(): return display, None
    controller.find_usb = lambda: None
    controller.bluetooth = wireless
    with patch('agent_pets_habitat.companion.asyncio.sleep', new=sleep):
        await asyncio.wait_for(controller.run(), 3)
    assert operations == ['snapshot', 'intentional_rest', 'closed']
    assert not habitat.listeners
