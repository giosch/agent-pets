# Web setup ownership prototype — gate 2

Gate 1 passed by user report on the managed arm64 Mac with Python 3.14.
This is a test candidate, not promotion of the final gift lifecycle.

## Implemented

- First welcome and Settings → Web setup persist management mode. TinyUSB keeps
  VID/PID and canonical unit; its product becomes `Agent Pets Web Setup` and its
  USB serial becomes `<unit>WEB` (alphanumeric so Windows pyserial retains it).
  Older prototype `<unit>-WEB` descriptors are also excluded. Done commits completion and restarts in live
  identity. No welcome banner overlays a live session. Physical Done exits an
  abandoned tab; update/commit prevents settings, exit and deep sleep.
- Management rejects legacy USB scene/maker writes and Bluetooth frames before
  dispatch. Bluetooth remains initialized for local boot health but does not
  advertise/accept connections. Live Web-capable firmware rejects flash mutations.
- The companion vetoes either Web product or serial before opening, even on Find
  or a saved unit. It checks role after opening for enumeration races. The manual
  serial display rechecks descriptors on every reopen. Other desktop devices keep
  their existing behavior. Web-capable devices use the browser updater.
- Browser USB management saves one validated setting at a time. Firmware goes to
  the inactive app slot using the existing acknowledged update protocol. Complete
  image/manifest identity, size and digest are checked before begin. Retry is only
  for an identical lost-ACK chunk. Finish success is confirmed by the same unit's
  expected version/build after boot. Pending recovery is per unit; reload/reconnect
  never starts a transfer. Verification retries only the user-selected serial port.
- Versioned UI, manifest and image are packaged together, with an atomic complete
  offline cache. The identical bundle is included in the Python candidate. Explicit
  `agent-pets web-setup` serves those static files on loopback for 15 minutes. There
  is no website-to-localhost control interface or second updater implementation.
- Wireless consent/enrollment stays in the companion's existing Go wireless step
  after Done. Browser Done alone does not enroll wireless or instruct unplugging.

## Required physical proof (pending)

Windows maker evidence, 2026-12-03: 0.2.0 `web-prototype-1` booted in app1;
Done persisted completion, restored canonical live USB and accepted a scene;
live firmware flashing was refused; rearm restored Web setup. Windows pyserial
lost the hyphenated serial, so 0.2.1 `web-prototype-2` used an alphanumeric suffix.
It booted in app0 with serial `ECD61B3B2B88WEB`, verified settings/readback and
invalid-value rejection, rejected scene writes, and was excluded before open
both unbound and pinned with Find. Brightness 100, volume 95, battery enabled,
Monke/Pine Grove preferences survived. The final preview also moves the header
button beside the battery indicator. Mac ownership and browser transfer proof
remain required; Python maker transfers do not satisfy browser update acceptance.

Final maker check: 0.2.2 `web-prototype-3` started and confirmed in app1; the
other slot contains confirmed management-capable 0.2.1. Settings/readback,
bad-setting rejection, scene exclusion, pinned/unbound pre-open exclusion,
Done/live scene/live-flash rejection and rearm all passed on the actual device.
It is left in Web setup for the Mac check. Firmware size 3,222,592 bytes, SHA-256
`c7b3b8546a7c15f4f51d727ae01437f8dbf7fde128a6fd67882ab9cfbaad29c2`.

Candidate [0.2.0a3](https://github.com/giosch/agent-pets/releases/tag/gift-test-python-v0.2.0a3)
passed [Python 3.14 and native Apple-silicon CI](https://github.com/giosch/agent-pets/actions/runs/47131337030),
including the installed versioned runtime, native imports, real launchd PID and
cleanup. CI explicitly did not test physical hardware or TCC permissions. Wheel
SHA-256 `4b759136f7e809ed636b710621c155af9fbeee61d08e27104ff80b7e177664ab`.

The [versioned preview](https://pets.giosch.com/device/releases/web-prototype-3/)
and [copy page](https://pets.giosch.com/test/) are deployed. HTTPS UI/modules,
manifest and complete image were byte-checked against the identical bundle inside
the wheel. Prototype 1's offline cache was reopened with its local server stopped;
Mac offline update acceptance remains pending. The root welcome/download rollout,
production lifecycle and gift promotion remain later gates.

1. Maker provisions the management-capable image without erasing preferences/bonds.
   Capture both OSes' product/serial/VID/PID and canonical device_info across modes.
2. Install the latest candidate using the test page's copy button. Use its bounded arm/open
   helpers if the 15-minute window expires. Keep real coding hooks firing.
3. In Web setup, the companion reports that state and never opens its serial port.
   Chrome Connect succeeds without stopping the companion. Settings survive reconnect.
4. Done clears the banner, restores normal USB identity, and a fresh scene appears.
   Re-enter Web setup while hooks fire. Close Chrome; use physical Done and recover.
5. From a fresh companion display enrollment, Done followed by Go wireless must
   verify unit and consent before USB is removed. Existing paired-profile success
   does not prove first-time enrollment.
6. Exercise a browser update and reconnect verification, then interrupted transfer,
   browser closure, lost finish acknowledgement, bad image/board, both slots and
   failed-start rollback at gate 4. Never accept apparent success from finish ACK alone.
7. Save offline; close/reopen the exact versioned URL with networking disabled.
   With browser storage removed, serve the installed identical bundle explicitly.

Do not promote until physical ownership works on the managed Mac. Before handover,
both bootable slots need a known-good management-capable baseline, and battery-fitted
case recovery must be rehearsed. Existing 0.1.6 fallback is not that baseline.
