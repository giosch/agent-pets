# Firmware update QA: hardware evidence

Gate 4 of the [accepted plan](macos-python-plan.md). **Hardware, background cache
and Mac offline Chrome update/tab-closure checks passed, 2026-12-03.**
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

Completed [evidence reports](qa/2026-12-03-firmware/) are tracked in this checkout.
The maker workspace's `.debug/web-update-qa/` also retains the initial readings,
transfer intents, harness, image build logs and metadata.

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
| Lost first chunk ACK and lost final ACK during each valid update | One begin and one finish per update; identical chunk retry; same unit reconnected with the expected version/build in the other slot. |
| Failed startup after an explicitly acknowledged installation | Watchdog/bootloader returned to the previous healthy version and slot; the failed version was never confirmed as success. |
| Known-good baseline provisioning | The exact pinned 0.2.2 image was installed, booted and verified in both app slots. |

The two successful transfers changed **app1 / 0.2.2 / web-prototype-3** to
**app0 / 0.2.3 / web-update-qa-1**, then **app1 / 0.2.4 / web-update-qa-2**.
Web setup persisted through each reboot and verification. Device-local startup
completed without a Mac connected.

The failed-startup probe was repeated with a stricter acknowledgement assertion:
`fw_finish` explicitly acknowledged all **3,222,512 bytes**, before the device-local
watchdog and bootloader restored **0.2.4 in app1**. Same unit, same previous slot,
unchanged preferences; `verifyUpdate` rejected 0.2.99 as an unconfirmed target.

All eight recorded preferences matched before and after the checks: brightness 100,
volume 95, unmuted, voice disabled, idle timeout 5 minutes, battery fitted,
character index 2 and scenery index 0. Done then restored normal USB identity and
cleared the welcome state; brightness, audio and battery settings were checked
again in normal mode. All USB test handles and the temporary static QA server closed.

## Background browser check

To avoid desktop input while the maker was gaming, testing used hidden in-app
browser tabs. The public page saved its verified release for offline use. The
identical bundled 0.2.2 application and image were then saved from a loopback-only
static server. After that server stopped and its listening socket disappeared,
a browser reload still loaded the page and completed firmware metadata/image
validation. This proves cached page and complete-image availability with the origin
offline; it does not prove a USB update from Chrome while offline.

The in-app browser's USB request remained pending at device selection. The tab was
closed without using desktop input. Actual Chrome port selection, transfer and
post-reboot reconnect remain manual acceptance items. The production protocol
SHA-256 was `9bda8729d223cf5a10e9f641854b4c4ebe37e311b979b8af0f1eb040723d9bdb`,
identical to the published Python 0.2.0a5 browser bundle.

## Image identities

These are QA artifacts, not promoted recipient releases. The healthy 0.2.4 image is
available on the versioned [Mac update test page](https://pets.giosch.com/device/releases/web-update-qa-2/).
Healthy images use the current firmware source with version/build metadata changed.
The strictly local rollback probe deliberately makes the startup health check fail.

| Image | Size | SHA-256 |
|---|---:|---|
| 0.2.3 / web-update-qa-1 | 3,222,592 | `4c36f13ae9b9a750b80f5d7ccce32ea6459dc667af34eee272681607642e5d6b` |
| 0.2.4 / web-update-qa-2 | 3,222,592 | `56476ecc500e93ec7206d1c7115fb380bb91a4ee41c247934e05c3b453b37f15` |
| 0.2.99 / rollback-qa-never-ship | 3,222,512 | `90b3621292457eb0a2320c10e23525e007b7d749fdc69bf06636d757efaac457` |

Built with installed ESP32 Arduino core 3.3.13, LovyanGFX 1.3.0 and NimBLE-Arduino
2.5.2. The rollback probe remains outside all release/recipient firmware directories
and was never served or published as a recipient download. It was installed only
for the controlled failed-startup trials, then replaced by the verified baseline.

## Still required

- Battery-fitted assembled-case ROM recovery and final recipient artifact promotion.
- Restore and boot a management-capable known-good image in both slots after the
  final interrupted transfer; that check can leave the spare slot incomplete.

After the background run the device was left on **0.2.2 / web-prototype-3 in app1**,
with that image also verified in app0. The maker then reported that all five Mac
steps passed, explicitly including the offline Chrome update to **0.2.4**, Done,
both agents and Bluetooth reconnect without pairing again. The active slot after
that manual update was not captured. The published Python 0.2.0a5 bundle still
carries the known-good 0.2.2 image; the separate QA website carries tested 0.2.4.

The maker then closed the Mac Chrome tab during the offered 0.2.2 transfer and
reported that all steps passed: the pet stayed on **0.2.4**, with no automatic
update restart after reconnect. The active slot was not captured. A subsequent
USB plug-in while connected over Bluetooth coincided with a Python crash.
The crash report identifies Mac17,9, Python 3.14.10, macOS 27.2.1, and a native
`hid_exit`/IOHIDManager cleanup trap during interpreter finalization, 30 seconds
after wake. It does not establish why the worker exited or prove that USB caused
the exit. The maker subsequently reported all a6 cable-switch checklist steps
passed, with no crash switching between USB and Bluetooth. That includes the
checklist's repeated switching, sleep/wake and Pause/Resume. No firmware change
was needed for that companion fix.

Use the [short Mac firmware checklist](mac-firmware-update-qa.md) when the maker is
ready for the remaining browser and Bluetooth checks. It is not necessary to stop
using the Windows PC for those Mac-side steps.
