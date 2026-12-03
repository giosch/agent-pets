# Agent Pets gift: build, acceptance, and recovery

Target: LCDWIKI ES3C35P, Apple-silicon Mac, macOS 15+, Codex and Claude Code.
Permanent welcome page: https://pets.giosch.com/ . The Python companion uses
`companion-vX.Y.Z` releases; existing signed desktop releases are unchanged.

## Build and install

The **Companion release** workflow builds the board firmware, matching browser
updater and Python wheel, validates their identities, and runs browser and native
Mac lifecycle checks. `companion-vX.Y.Z` tags publish an immutable **prerelease**
after build, browser and Intel Mac checks pass. Apple-silicon CI and physical
hardware acceptance are recorded separately. Promote those same assets after
the physical Mac check; do not rebuild them. See [release maintenance](companion-release.md).

The firmware build uses Arduino CLI 1.6.0, Arduino-ESP32 3.3.13, NimBLE-Arduino 2.5.2, LovyanGFX
1.3.0 and ES3C35P driver commit `64a7cfb496bfa9417c22d361e50c853d4dc21d2f`.
The maker installs build tools; the recipient does not.

The recipient needs existing uv, Python 3.14 and Chrome. Copy the pinned setup
command from the website and paste it into Terminal. No sudo, application security
exception or Arduino tools are required. The installed runtime has pinned binary
USB/Bluetooth dependencies and stable hook paths. On the first display, complete
Chrome USB Web setup and Done, then enable agents in Connections and approve their
hooks. Go wireless guides pairing. Hooks start one companion when needed; it exits
after the last session and settings hold end. Nothing starts merely from login.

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

Record Mac model/chip: ______  macOS: ______  Chrome: ______  companion/firmware/build: ______

- [ ] Run the website's pinned command in a clean Mac account with the stated
      prerequisites. Record prompts; verify the installed runtime and hooks.
- [ ] With Chrome running, plug in a data cable and click its USB invitation.
      The correct root page opens. If unreliable, record the accepted fallback:
      on-screen `pets.giosch.com`; retain the hardware-CDC firmware build option.
- [ ] Observe a real event from Codex and Claude Code over USB.
- [ ] Grant Bluetooth to the demand-launched Python runtime, pair the named pet, observe an
      event from each agent over Bluetooth, and switch between USB and Bluetooth.
- [ ] Close the page, sleep/wake, unplug/replug, logout/login. Only one stream
      drives the pet; no permanent terminal or repeated pairing is needed.
- [ ] Finish setup. Cable replug with battery power retained stays quiet.
      Set up another Mac re-enables the invitation after one intentional restart.
- [ ] Install two successive firmware versions. Verify slot alternation,
      displayed version, brightness/audio/artwork settings, and retained bonds.
- [ ] Disconnect during transfer (also while battery-powered). The old firmware
      remains available; reconnect and retry. A corrupt/wrong-board image fails.
- [ ] Boot a deliberately failing **test-only** candidate and verify the actual
      shipped bootloader returns to the previous image. Keep the known-good build.
- [ ] Upgrade, paused reinstall and rollback the companion; verify both hooks,
      the installed runtime, retained preferences and Bluetooth permissions.
- [ ] Uninstall removes only Agent Pets hooks/activation/runtime, preserving other tools.
- [ ] Rehearse maker recovery in the assembled enclosure with the intended
      battery/power arrangement. Return the gift to welcome mode and remove
      maker pairing/session data before handover.

No Mac hardware acceptance is claimed until these entries are completed.

## Maker-only recovery

Keep the build's `firmware.bin`, `bootloader.bin`, `partitions.bin`, `firmware.elf`,
manifest and partition CSV together. Keep an independently tested known-good
version. Identify the actual board and its canonical factory MAC before writing.
The unit ID is that MAC in uppercase hex without separators.

`maker-recovery.zip` contains the current build at its root and a physically
tested **0.2.2 web-prototype-3** app-only baseline under `known-good/`. That baseline
is for maker recovery, never a second everyday updater. Its SHA-256 is
`c7b3b8546a7c15f4f51d727ae01437f8dbf7fde128a6fd67882ab9cfbaad29c2`.
Candidate firmware at the archive root is not independently known-good until its
physical acceptance is recorded. Preserve NVS and bonds during recovery.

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
is driven by the Pages workflow; the CNAME file is tracked in `site/`.
Pages reads actual published companion metadata, validates the wheel and browser
bundle, and serves accepted and preview feeds separately. A preview is clearly
labelled and never offered by the ordinary companion update checker.
