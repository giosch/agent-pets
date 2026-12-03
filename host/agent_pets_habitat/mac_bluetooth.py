"""Connected-peripheral retrieval for the pinned Bleak 3.1 macOS backend."""
import asyncio


async def connected_devices(service):
    # A pet connected by macOS HID stops advertising. Preserve the exact
    # peripheral/central-manager pair expected by Bleak's CoreBluetooth client.
    from CoreBluetooth import CBUUID
    from bleak.backends.corebluetooth.CentralManagerDelegate import CentralManagerDelegate
    from bleak.backends.device import BLEDevice
    manager = CentralManagerDelegate()
    await asyncio.wait_for(manager.wait_until_ready(), 5)
    peripherals = manager.central_manager.retrieveConnectedPeripheralsWithServices_([
        CBUUID.UUIDWithString_(service)])
    return [BLEDevice(str(p.identifier().UUIDString()), p.name(), (p, manager)) for p in peripherals]
