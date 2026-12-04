# ES3C35P hardware and build

The supported board is LCDWIKI ES3C35P: ESP32-S3, 16 MB flash, 8 MB OPI PSRAM, 3.5-inch 320×480 ST77922 QSPI touchscreen. The native habitat uses 480×320 landscape with PSRAM RGB565 sprite rendering, up to three pets, hidden touch-revealed controls and rotation options.

## Pinned toolchain

- Arduino CLI 1.6.0; Arduino-ESP32 3.3.13.
- LovyanGFX 1.3.0; NimBLE-Arduino 2.5.2.
- ES3C35P driver 1.0.1, commit `64a7cfb496bfa9417c22d361e50c853d4dc21d2f` from JasonBolbach/ES3C35P. Release CI installs the driver with Arduino library metadata.
- FQBN: `esp32:esp32:esp32s3:FlashMode=qio,FlashSize=16M,PSRAM=opi,PartitionScheme=custom,USBMode=default,CDCOnBoot=default,UploadMode=default`.

The authoritative build invocation and dependency installation are in the Companion release workflow. With those dependencies installed:

```sh
python tools/build_firmware.py --version 0.3.1 --build-id YOUR_SOURCE_ID --out compiled-firmware
```

Pass `--arduino-cli` and `--config-file` when the tools are outside PATH. This compiles and packages; it does not flash. `--hardware-cdc` builds the hardware Serial/JTAG fallback. The normal image uses software CDC for device ownership identity. Generated artwork and audio headers are checked in; changes require the [artwork pipeline](artwork.md).

## Current flash layout

The sketch's custom partition table is `ab4m-v1`: NVS at 0x9000 (0x5000), OTA data at 0xe000 (0x2000), app0 at 0x10000 (4 MiB), app1 at 0x410000 (4 MiB), FFat at 0x810000, and coredump at 0xff0000. Older 3 MiB-layout devices require one maker provisioning step. Ordinary recipient A/B updates never replace the bootloader/partition table or erase all flash. See [maker recovery](recovery.md).

## Pinout and rendering

| Signal | GPIO |
| --- | --- |
| LCD CS / SCLK | 10 / 12 |
| LCD D0 / D1 / D2 / D3 | 11 / 13 / 14 / 9 |
| Backlight | 41 |
| Touch SDA / SCL | 38 / 39 |
| Touch reset / interrupt | 48 / 47 |
| I2S MCLK / BCLK / WS / data | 17 / 18 / 21 / 15 |
| Speaker amplifier | 1, active low |

Touch uses I²C address 0x55 and ES8311 audio uses 0x18 on the shared bus. ST77922 transfers require even start columns and widths; full-width PSRAM sprite transfers satisfy the alignment constraint. Touch/audio share the display driver's I²C locking. A connected speaker is required.

## Device behavior

Touch a pet for the real local session title, source and activity. Temporary bubbles prioritize approvals/questions/failures. Actual successful plan/task-list observations can provide progress counts; no inferred percentages or ETAs. Optional five-phrase spoken status defaults off and honors master mute/volume. Audio initialization failure is shown in settings. Digital attenuation and the codec's 0 dB ceiling avoid excessive button-tone gain.

USB scene records and native vendor-defined HID/custom GATT carry activity. The HID descriptor has no keyboard/mouse usage. Pairing is explicit; Go wireless guides native OS pairing. Distinct states identify PC, companion and backend connection; transport switch/reconnect sends a fresh snapshot. Settings → Web setup transfers exclusive device management to Chrome. Use its acknowledged A/B updater, online or through `agent-pets web-setup` offline.

Eco is normal: 160 MHz CPU, animation rendering up to 8 fps, responsive touch, slower static redraws, idle audio shutdown, and coalesced snapshots. The prebuilt Arduino SDK does not enable automatic CPU light sleep. Saved brightness and idle-screen-off controls are separate from confirmed deep sleep. BOOT wakes deep sleep; a long BOOT press opens the power menu with release suppression. Battery estimation is opt-in after fitting a battery, and charge/current claims require measurement. A fitted battery means USB unplug/replug is not a reset.

### Screen-off and audio

The backlight stays off through boot until the first complete frame is transferred, and through screen-off until a fresh wake frame. Waking from dimming retains its valid frame. Web setup entry, exit and update restart show a neutral transition card; the backlight is disabled and panel memory cleared before restart or deep-sleep teardown. Firmware compilation cannot establish absence of physical scanout/reset flashes.

Settings → Try demo opens a single-pet animation viewer for the selected character. Previous and Next wrap through every exported pose, Replay restarts its intro, and a one- or two-word caption explains the activity. End demo returns to the current live scene; incoming agent activity continues updating behind the viewer. Viewer controls remain visible. Settings and the viewer omit the habitat clock/battery header overlays so they cannot cover buttons.

Maker USB checks can exercise the same viewer controls with `{"type":"demo","action":"start"}` and actions `previous`, `next`, `replay`, `status`, or `stop`. Status reports the pose, caption, index and count. Management ownership blocks these commands during Web setup and updating, just like the other live USB commands.

Static settings and Power screens redraw on visible changes. During connected screen-off, touch GPIO47, BOOT edges, USB receive and queued Bluetooth records signal the display task, with a 250 ms fallback for missed edges. Touching a dimmed or dark screen wakes it; that touch is consumed until finger release. Repeated scenes, routine clock updates and matching [transport heartbeats](habitat-protocol.md#physical-transport-binding) preserve the idle timer. New activity restores brightness and releases the audio sleep state before a spoken alert is queued.

Button clicks have eight pending slots separate from the latest pending spoken status; a click interrupts speech, while another status waits. Voice fragments end on complete DMA buffers, with a zero-padded tail. After 1.5 seconds of silence the audio worker powers down the codec, releases the I²S channel and waits for another request. `audio_status` reports queued clicks, complete click writes, overflow and startup/write failures, the last audio write, and sampled GPIO17 master-clock edges; `power_status` includes actual backlight output, cumulative touch interrupts and reads for comparing quiet screen-off intervals. These USB diagnostics do not measure audible output, whole-board current or battery runtime.

### Battery reporting

Settings → Battery → Installed is an explicit, saved setting and defaults off. Connector voltage cannot reliably detect a pack: the empty connector was observed at about 4.11 V from the charger. With Installed off, the firmware skips ADC sampling, hides the Bluetooth Battery Service and stops its notifications. Toggling service visibility sends a GATT Service Changed indication while preserving the vendor HID and habitat handles; a PC may retain an older percentage in its own cache.

With Installed on, GPIO8 reads BAT+ through the board's 100 kΩ / 100 kΩ divider. The firmware doubles calibrated ADC readings, accepts samples from 2.50–4.40 V and samples in bursts every 15 seconds. The displayed and Bluetooth percentages use the same estimate, rounded to five-percent steps. Charging and load affect this voltage-based estimate; it is not a fuel gauge. The default curve reaches a displayed 100% at 4.160 V after rounding, so it has no fixed 95% ceiling.

If the fitted pack is known to be fully charged but the estimate reads low, Battery → Mark full → Tap if fully charged saves a fresh valid reading as this pack's full reference. This calibrates the estimate, not the ADC's physical voltage measurement; the raw reading remains unchanged. References from 4.050–4.300 V affect only the upper curve above 4.000 V. A 4.128 V full reference first rounds to a displayed 100% at 4.103 V. Turning Installed off resets the reference before removal is committed; both device and Web settings share that path. Fitting a new pack starts with the default 4.200 V reference. Invalid saved values fall back to the default. Web `settings_set` accepts `battery_full_mv` only for an installed pack, within the valid range and 30 mV of a fresh valid sample; this is an explicit user-confirmed full point, never an automatic USB action.

The habitat battery icon adds a plug while USB data is active; Battery settings state whether USB data is active and keep charge state unknown. Software CDC uses an awake, enumerated USB bus; hardware CDC can only observe an open host serial connection. Neither detects a wall charger, current into the pack, or charge completion. The [board schematic](https://www.lcdwiki.com/res/ES3C35P/ESP32-S3%E5%8E%9F%E7%90%86%E5%9B%BE.pdf) exposes BAT_ADC but does not connect VBUS sensing or the charger CHRG pin to the ESP32. Host sleep and unplug may both stop USB data, so absence of the plug does not mean the battery is discharging.

A USB `battery_status` request returns only `{"event":"battery","installed":false}` when disabled. When enabled it includes raw voltage, percentage, `full_mv`, `usb_active`, and `charging: null` after a valid reading. Web settings also expose `battery_full_mv`, `battery_usb_active` and `battery_charging: null`. Turn Installed off after removing the pack.

For advanced foreground transport diagnostics, `serial-display --port PORT` and `bluetooth-display --transport auto|hid|gatt` use the selected standalone host profile. Stop competing bridge/companion processes before using a diagnostic bridge. Mac installation normally manages the live connection automatically.

For Linux foreground HID diagnostics, `host/agent_pets_habitat/install_resources/70-agent-pets-hid.rules` is the device-specific udev permission rule for the active desktop user. It is not a login service or an automatic installer; physical Linux transport acceptance remains separate.

### Physical feedback checks

On a test candidate, compare audible clicks with `audio_status` counter deltas for isolated demo Next taps, other settings buttons, rapid taps with voice enabled, and taps separated by more than 1.5 seconds so the codec parks. A complete I²S write is not proof of audible output; the intermittent isolated-click report still requires this check. Watch cold boot, dim wake, screen-off wake, deep-sleep entry/BOOT wake, Web setup entry/Done, and update restart for old frames or flashes. Confirm the USB-data plug on a computer, its removal when the data bus stops, and the unknown-charge wording on a wall charger. Check raw `battery_status` millivolts against a meter before adjusting the estimate.
