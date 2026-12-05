# Changelog

## 1.0.1 — Release candidate

- Keep the existing offline pose and compact connection symbol. Tapping the symbol distinguishes intentional companion rest from an interrupted connection and shows actual USB/Bluetooth presence.
- Require a fresh complete scene after transport reconnection or expired companion activity, preventing stale scenes from appearing live.
- Preserve acknowledged intentional rest during interrupted Bluetooth writes and late shutdown cancellation.

## 1.0.0 — 2026-12-04

- Unify the on-demand companion, touchscreen firmware, browser setup and offline updater under one release version for supported Mac, Windows and Ubuntu computers.
- Preserve button feedback during competing speech and idle audio shutdown; add bounded startup retry and audio diagnostics.
- Keep the backlight dark until a complete boot/wake frame is ready, and show deliberate Web setup/update transitions before restarting.
- Add explicit full-battery calibration and an active-USB indicator while keeping actual charge state unknown.
- Add the on-device animation viewer and preserve authored pose timing, including the complete Monke external-tool loop.

## 0.3.2 — Preview candidate

- Start with one local agent and the physical pet. Complete first use after its wired display acknowledges the new chat.
- Offer platform-matched setup and maintenance commands, selectable browser pets, and recovery guidance after a disconnected tab.

## 0.3.1 — Unreleased

- Consolidate the ESP32-S3 touchscreen, Python companion, Web setup/updater and browser renderer.
- Move shared persistence, hook normalization, control and runtime provisioning into maintained modules while preserving installed identity and transaction contracts.
- Retire C6/SDL, menu bar/packaged desktop, preflight and obsolete recipient updater paths; remove prototype artifacts and stale documentation.
- Preserve reviewed Monke production inputs, exact recovery baseline and meaningful installation/lifecycle/browser coverage. Document deferred browser integration gaps.

## 0.3.0 — Preview, 2026-12-03

Matching Python, S3 firmware, browser setup/update assets and immutable release metadata. Transactional on-demand Mac setup/maintenance, native HID cleanup and offline recovery packaging. Exact-artifact physical acceptance remains pending; see docs/qa/2026-12-03-companion-release.json.

## Project evolution

The November 2026 fork added portable Claude Code/Codex habitats, then adopted Agent Pets naming and the ES3C35P S3 touchscreen. December work introduced the on-demand Mac companion, exclusive Web management and safe A/B updates. Original C6 notification display, SDL simulator and menu bar releases are retired. Their release history remains in Git; copyright/license attribution is preserved in LICENSE.
