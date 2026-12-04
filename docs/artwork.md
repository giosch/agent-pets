# Artwork and reproducibility

Browser authoring manifests live in `assets/habitat/packs`; current Clawd SVGs are in `assets/svg-animations`. The browser's Clawd/Patch Fox and Tidepool/Pine Grove scenery are runtime assets, not remnants to remove. Pack export/install is described in [the activity protocol](habitat-protocol.md#renderer-packs). The installed Mac companion and standalone browser have separate pack directories.

## Monke production

The current character has 35 poses. `assets/monke/production/plates` are source drawings, recipes live beside them, and `cuts` contains the current reviewed SVGs, timing, metadata, palette previews and receipts. The approval pose uses `plate-study/approval-v3`; its source material drawings are consolidated under `assets/monke/source/approval`. `assets/concepts/monke/master-reference-v1.png` is an active source. Historical names do not make those dependencies disposable.

`tools/monke/pipeline.py` now holds only common material/SVG primitives required by production and the frozen checker. The old pilot build/export and browser checker are retired. Production correction modules remain because the compiler imports them.

Install `tools/monke/requirements.txt` and Playwright for authoring. From the repository root with `host` on PYTHONPATH:

```sh
python -m tools.monke.batch audit
python -m tools.monke.production POSE
python -m tools.monke.batch verify POSE --browser /path/to/chrome
python -m tools.monke.gallery --export
```

Rebuilding a pose is an artwork change; it requires new art/motion/technical review before export. Existing approvals hash **exact bytes** of both palette GIFs, SVG, timing, candidate metadata, master reference, palettes, `tools/monke/REVIEW.md`, and `tools/monke/plate_review.py`. Do not reformat those files or replace the reviewer as cleanup. `.gitattributes` protects reviewed text against line-ending conversion. Only superseded history receipts are disposable. Run audit against the current bytes; all 35 states must remain accepted.

## Device artwork and audio

`tools/export_device_art.py --browser /path/to/chrome` bakes the SVG packs plus accepted `assets/monke/production/monke.zip` into the native RGB565 header. The exporter fails when the Monke archive is missing, rather than silently dropping the character. Read `--help` for the output option. The checked-in `device_art.h` is a required current build input; firmware compilation alone does not prove regeneration works.

Validate exports in a disposable checkout: audit all 35 poses, rebuild the archive, check every pose/palette survives its round trip, and generate a temporary device header containing Clawd, Patch Fox and Monke. Keep signed-off source and generated outputs unchanged during an inventory/formatting cleanup.

Device export records explicit exposure timestamps in `artFrameTimes`. Discrete SVG plates retain every authored boundary, including the exact intro endpoint; continuous artwork retains bounded 8 fps sampling. Firmware selects the latest exposure on that clock and repeats only the declared waiting interval. Monke's external-tool cloud sequence repeats its complete action; approval and other intentional intro/hold states retain their separate phases.

After changing animation timing or regenerating the device header, run `python -m pytest host/tests/test_device_animation_timing.py` and `python tools/verify_device_art.py --browser /path/to/chrome`. The first checks all authored schedules and compiles assertions against the actual C++ selector across the initial sequence and four repeats. It needs a C++14 compiler (or the installed ESP32-S3 compiler on Windows). The second compares decoded device pixels with browser playback at the start, middle and final millisecond of every Monke exposure across the initial sequence and two repeats. These checks cover native export/playback separately from the frozen source-artwork verifier.

Voice sources are the five WAVs and phrase metadata in `assets/device/voice`. `tools/generate_device_voice.ps1` produces offline Windows speech; `tools/export_device_voice.py` encodes it into the checked-in IMA ADPCM header. Button sounds and spoken status use the existing device mute/volume path. No runtime cloud speech or transcript text is involved.
