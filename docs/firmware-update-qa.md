# Firmware update QA: hardware evidence

Gate 4 of the [accepted plan](macos-python-plan.md). **Partial, 2026-12-03.**
The assembled, battery-fitted ES3C35P was connected to the maker's Windows PC.
Unit `ECD61B3B2B88`, 16 MiB flash, frozen `ab4m-v1` layout, two 4 MiB app slots.
The initial firmware was **0.2.2 / web-prototype-3 in app1**, normal USB role.

## Method and evidence

The maker's Node harness imports the production website's `SerialRPC`,
`streamFirmware`, `requireWeb` and `verifyUpdate` from `site/device/protocol.mjs`.
A Python/pyserial child process supplies real USB bytes through a Web Serial-shaped
adapter. This exercises the actual updater and device together; it does **not**
establish that Chrome's port picker, browser lifecycle or offline cache works.

The matching port is selected by VID/PID and the exact enrolled unit serial before
opening it. Every reconnect also verifies device information. Web setup is persisted
before testing. The normal application, bootloader, partition table and NVS are never
ROM-erased or factory-flashed during these checks; update commands target the spare
application slot.

Local reports are retained in the maker workspace's `.debug/web-update-qa/`:
`initial.json`, `web-baseline.json`, `negative-checks.json`,
`update-intent-0.2.3.json`, `update-0.2.3.json` and `normal-mode-after.json`.
The workspace also retains the maker harness, image build logs and metadata.

## Passed checks

| Check | Observed result |
|---|---|
| Corrupt, truncated or wrong-board release | Production updater rejected it before any serial write. |
| Wrong board/layout or oversized begin sent directly to device | Device rejected it. |
| Modified embedded model identity | Device rejected the first chunk. |
| Duplicate chunk | Same acknowledged offset; no duplicate data write. |
| Out-of-order chunk and premature finish | Device rejected them; active firmware stayed unchanged. |
| Cancellation | Abort completed without selecting a new boot slot. |
| Complete image with deliberately wrong declared SHA-256 | Device rejected finish; active firmware stayed unchanged. |
| USB transport closed during a partial transfer | Device timed out after 15 seconds; same firmware/slot returned. |
| Lost first chunk ACK and lost final ACK during a valid update | One begin and one finish; identical chunk retry; same unit reconnected with the expected version/build in the other slot. |

The successful transfer changed **app1 / 0.2.2 / web-prototype-3** to
**app0 / 0.2.3 / web-update-qa-1**. The update stayed in Web setup through reboot
and verification. Device-local startup completed without a Mac connected.

All eight recorded preferences matched before and after the checks: brightness 100,
volume 95, unmuted, voice disabled, idle timeout 5 minutes, battery fitted,
character index 2 and scenery index 0. Done then restored normal USB identity and
cleared the welcome state; brightness, audio and battery settings were checked
again in normal mode. All USB test handles and the temporary static QA server closed.

## Image identities

These are local test artifacts, not promoted recipient releases. Healthy test images
use the current firmware source with version/build metadata changed. The separately
named rollback probe deliberately makes the startup health check fail.

| Image | Size | SHA-256 |
|---|---:|---|
| 0.2.3 / web-update-qa-1 | 3,222,592 | `4c36f13ae9b9a750b80f5d7ccce32ea6459dc667af34eee272681607642e5d6b` |
| 0.2.4 / web-update-qa-2 | 3,222,592 | `56476ecc500e93ec7206d1c7115fb380bb91a4ee41c247934e05c3b453b37f15` |
| 0.2.99 / rollback-qa-never-ship | 3,222,512 | `90b3621292457eb0a2320c10e23525e007b7d749fdc69bf06636d757efaac457` |

Built with installed ESP32 Arduino core 3.3.13, LovyanGFX 1.3.0 and NimBLE-Arduino
2.5.2. The rollback probe remains outside all release/recipient firmware directories
and was not flashed or served by the browser QA server in this session.

## Still required

- Second successful update exercising app1 and verification of preserved preferences.
- Current-firmware failed-startup/watchdog rollback trial. An older 0.1.99 rollback
  trial passed previously; that does not count as this build's acceptance.
- Chrome UI update, actual tab closure during transfer, reconnection and offline
  cached update. Windows Computer Use stopped because its browser safety check
  could not reliably determine Chrome's current URL. No browser update was attempted
  after that stop; the in-progress USB test was allowed to finish safely.
- Mac wireless reconnect without re-pairing after updates, proving existing bonds.
- Provision and verify a management-capable known-good baseline in both bootable slots.
- Battery-fitted assembled-case ROM recovery and final recipient artifact promotion.

The device currently runs **0.2.3 / web-update-qa-1 in app0**, in normal mode.
The published Python/browser bundle still carries the known-good **0.2.2** baseline.
Gate 4 and final handover remain incomplete.
