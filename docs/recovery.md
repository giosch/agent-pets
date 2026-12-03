# Maker provisioning and recovery

Target: LCDWIKI ES3C35P, `ab4m-v1`. Recipients use Chrome A/B updating; the following is maker-only recovery.

## Maker-only recovery

Keep the build's `firmware.bin`, `bootloader.bin`, `partitions.bin`, `firmware.elf`,
manifest and partition CSV together. Keep an independently tested known-good
version. Identify the actual board and its canonical factory MAC before writing.
The unit ID is that MAC in uppercase hex without separators.

`maker-recovery.zip` contains the current build at its root and a physically
tested **0.2.2 verified baseline** app-only baseline under `known-good/`. That baseline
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


The repository stores the exact baseline under `firmware/recovery/es3c35p-ab4m-v1`. It is app-only, not an independently matched full factory image. The archive root contains the newly built bootloader, partition table, image, ELF and metadata; do not claim those candidate bytes have physical acceptance until the checklist passes.
