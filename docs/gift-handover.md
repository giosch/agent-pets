# Agent Pets gift: build, acceptance, and recovery

Target: LCDWIKI ES3C35P, Apple-silicon Mac, macOS 15+, Codex and Claude Code.
Permanent welcome page: https://pets.giosch.com/ . This is a separate unsigned
`gift-vX.Y.Z` channel; existing signed desktop releases are unchanged.

## Build and install

The `macOS gift` GitHub Actions workflow builds the board firmware and an arm64
DMG, including the complete Python runtime, USB/Bluetooth libraries, artwork,
and the matching firmware. A manual workflow run produces downloadable build
artifacts without publishing. A `gift-vX.Y.Z` tag publishes the matching release
and Pages metadata after the package job passes. Tag only maker-accepted builds.

Native build: install `desktop/requirements-build.txt` in a build environment,
then run `tools/build_gift_firmware.py --version X.Y.Z --build-id BUILD --out gift-firmware`
and `desktop/build.py --out installers --version X.Y.Z --channel gift --firmware gift-firmware`.
The firmware build uses Arduino-ESP32 3.3.13, NimBLE-Arduino 2.5.2, LovyanGFX
1.3.0 and ES3C35P driver commit `64a7cfb496bfa9417c22d361e50c853d4dc21d2f`.
The maker installs build tools; the recipient does not.

Open the DMG and **Install Agent Pets**. After a blocked first launch, use
System Settings → Privacy & Security → Open Anyway. Open the installed
`~/Applications/Agent Pets Habitat.app`. Connect USB, enable the chosen agent
integrations and approve hooks in their clients. Use Go wireless to open the
pairing window, then pair the matching device in System Settings → Bluetooth.
Finish setup in Connections; it works over either verified transport. The pet
restarts once to hide the welcome invitation. Closing the page leaves the
companion running. Enable startup at login to keep it available.

## Firmware boundary

The gift image uses `ab4m-v1`: NVS at 0x9000 (0x5000 bytes), OTA data at 0xe000
(0x2000), app0 at 0x10000 (4 MiB), app1 at 0x410000 (4 MiB), FFat at 0x810000,
and coredump at 0xff0000. Existing 3 MiB devices need **one maker factory
provisioning** before the new image can be used. Normal updates never change
the partition table, bootloader, preferences, or Bluetooth bonds.

Update display uses bundled `firmware.bin` and `release.json`. The display
validates its embedded product/layout/version descriptor and SHA-256, writes
the spare OTA slot, and only then selects it for boot. It confirms the trial
after local display/USB/Bluetooth startup, independent of the Mac. Do not use a
merged factory image or stock erase-first browser installation as an update.

## Manual Mac acceptance (not replaced by CI)

Record Mac model/chip: ______  macOS version: ______  DMG/build: ______

- [ ] Download the real DMG in a browser into a clean user account. Install
      without Python, Homebrew, Arduino, or a terminal. Record first-launch prompts.
- [ ] With Chrome running, plug in a data cable and click its USB invitation.
      The correct root page opens. If unreliable, record the accepted fallback:
      on-screen `pets.giosch.com`; retain the hardware-CDC firmware build option.
- [ ] Observe a real event from Codex and Claude Code over USB.
- [ ] Grant Bluetooth in the foreground app, pair the named pet, observe an
      event from each agent over Bluetooth, and switch between USB and Bluetooth.
- [ ] Close the page, sleep/wake, unplug/replug, logout/login. Only one stream
      drives the pet; no terminal/port selection/repeated pairing is needed.
- [ ] Finish setup. Cable replug with battery power retained stays quiet.
      Set up another Mac re-enables the invitation after one intentional restart.
- [ ] Install two successive firmware versions. Verify slot alternation,
      displayed version, brightness/audio/artwork settings, and retained bonds.
- [ ] Disconnect during transfer (also while battery-powered). The old firmware
      remains available; reconnect and retry. A corrupt/wrong-board image fails.
- [ ] Boot a deliberately failing **test-only** candidate and verify the actual
      shipped bootloader returns to the previous image. Keep the known-good build.
- [ ] Upgrade and rollback the companion; verify both hooks and the restored
      full .app. Recheck Bluetooth permission after an ad-hoc-signed upgrade.
- [ ] Uninstall removes only Agent Pets hooks/startup, preserving other tools.
- [ ] Rehearse maker recovery in the assembled enclosure with the intended
      battery/power arrangement. Return the gift to welcome mode and remove
      maker pairing/session data before handover.

No Mac hardware acceptance is claimed until these entries are completed.

## Maker-only recovery

Keep the build's `firmware.bin`, `bootloader.bin`, `partitions.bin`, `firmware.elf`,
manifest and partition CSV together. Keep an independently tested known-good
version. Identify the actual board and its canonical factory MAC before writing.
The unit ID is that MAC in uppercase hex without separators.

For an intact ab4m-v1 layout, enter ROM download mode with BOOT held during
RESET, release BOOT, then use standard esptool. Confirm the selected USB unit
and read/verify the partition table before proceeding. First flash and verify
the known-good **app-only** image at 0x10000, keeping ROM mode with esptool's
`--after no-reset`. Only after verification, erase the OTA-data sectors at
0xe000 (length 0x2000) and reset the device. No valid OTA data
selects app0. If interrupted, repeat in ROM mode. Do not erase all flash.

For initial factory provisioning only, back up flash first, write the matching
bootloader at 0x0, partition table at 0x8000, and app at 0x10000. Verify all
three writes before resetting OTA selection as above. This changes layout;
never apply it to a normal
recipient update. A fitted battery keeps the board powered when USB is removed:
USB replug is not a substitute for RESET. Do not gift an enclosure whose
recovery sequence you have not physically demonstrated.

## Domain setup

Enable GitHub Pages with **GitHub Actions** as the source for giosch/agent-pets.
Set its custom domain to pets.giosch.com, create a DNS CNAME from `pets` to
`giosch.github.io`, and enable HTTPS once GitHub validates DNS. Pages deployment
is driven by the gift workflow; the CNAME file is tracked in `site/`.
The page does not advertise an installer until a valid gift release is supplied.
