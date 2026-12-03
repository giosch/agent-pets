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

For advanced foreground transport diagnostics, `serial-display --port PORT` and `bluetooth-display --transport auto|hid|gatt` use the selected standalone host profile. Stop competing bridge/companion processes before using a diagnostic bridge. Mac installation normally manages the live connection automatically.

For Linux foreground HID diagnostics, `host/agent_pets_habitat/install_resources/70-agent-pets-hid.rules` is the device-specific udev permission rule for the active desktop user. It is not a login service or an automatic installer; physical Linux transport acceptance remains separate.
