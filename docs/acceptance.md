# Acceptance and remaining work

## Agent Pets 1.0.1

The owner requested a new release after testing the corrected compact connection UI. For this scoped connection-status patch, the [exact-artifact qualification record](qa/product-1.0.1.json) governs acceptance: tagged build/package and native/browser gates, isolated Windows installed-wheel lifecycle, same-unit A/B installation, real USB rest/interruption/recovery and stale-update rejection, and inspection of the compact/detail screen captures all passed. Astra reviewed the source and the qualification wording. The released companion was exercised over USB through intentional/unannounced close; the full hardware-bound idle timeout was not separately timed. Partial GATT cancellation was tested with a simulated receiver.

This release decision is scoped to these connection/UI fixes. The broader physical target-Mac/Ubuntu, full radio/sleep/logout and battery-only scenarios remain unverified; they are not described as passed or as newly waived. The 1.0.0 waiver remains scoped to 1.0.0. The broader checklist below remains the default for other future release changes.

## Agent Pets 1.0.0

The [1.0.0 acceptance record](qa/product-1.0.0.json) pins the final source, wheel and firmware hashes. Build/package, browser, Intel native Mac and exact-wheel Windows/Ubuntu CI passed. The published wheel passed isolated native Windows setup, idle exit, cold replay of both installed hooks, pause/resume and uninstall. The final firmware passed same-unit A/B installation, four complete audio writes without drops/failures, full-battery calibration persistence, screen-off/wake, timed deep sleep and Web ownership round trips. Public wheel and hosted updater bytes were verified against those qualified artifacts.

The owner explicitly approved stable 1.0.0 publication and waived the remaining manual platform checks on 2026-12-04. Exact-package physical managed-Mac, physical Ubuntu and the remaining Windows/Ubuntu hardware scenarios remain unverified, as recorded; they are not relabeled as passed. Earlier 0.3.x reports remain earlier-candidate evidence. The checklist below remains the default qualification policy for future releases.

## Recorded evidence

Managed Apple-silicon Mac installation, real USB/wireless agent activity, closed setup windows and sleep/wake passed by maker report on 2026-12-03. Later Web ownership, demand lifecycle and a6 cable-switch/Pause/Resume checks also passed by report. These establish those candidates' behavior, not acceptance of subsequent builds.

[Firmware hardware evidence](firmware-update-qa.md) and [machine-readable reports](qa/) record interrupted/bad transfer rejection, lost acknowledgements, both slots, explicit rollback, preferences, offline browser cache and Mac reported updates. The baseline image is preserved under `firmware/recovery/es3c35p-ab4m-v1`.

[0.3.0 preview evidence](qa/2026-12-03-companion-release.json) records automated/browser/native Intel checks and exact hashes for the older preview. [0.3.1 evidence](qa/companion-0.3.1.json) records the current refactored package, published by the version-tagged release workflow on 2026-12-04. Build/package, browser and native Intel Mac checks passed. Published wheel/source-distribution assets, firmware, recovery baseline and live website bytes were verified; 0.3.0's versioned setup URL remains available.

The maker reported the Mac checklist successful for Claude Code on 2026-12-04: installation and Connections, rollback/reinstallation and retained pause, matching offline firmware update with retained preferences/pairing, and Claude Code over USB/Bluetooth with closed setup windows and idle shutdown. Codex was not installed or tested on this Mac; its hardware testing is deferred to a future Windows companion and is outside this release's acceptance scope. This is physical acceptance by user report, separate from CI. Chrome version is intentionally unrecorded; exact wireless backend and individual CLI/editor client variants remain unrecorded.

Battery-fitted assembled-case recovery passed on 2026-12-04. Physical BOOT/RESET entered ROM mode; the complete flash was backed up and the installed bootloader/partition table matched the release. The pinned 0.2.2 image was written and verified in app0 before resetting OTA selection. Bootloader, partition table, NVS (including pairing storage), and all of app1 remained byte-identical through recovery. The maker confirmed the recovered screen and touch. The immutable 0.3.1 production browser protocol then updated app1, recovered from injected lost chunk/final acknowledgements without a second transfer, and verified the same unit/build and preserved settings. Both slots contain boot-tested management-capable images: 0.2.2 in app0 and 0.3.1 in app1. Done restored the normal USB identity. Post-ROM Bluetooth reconnection was not repeated; Mac Bluetooth passed before recovery and pairing storage was preserved.

The exact 0.3.1 artifacts were promoted to the accepted release on 2026-12-04. Tag/source and every asset ID, size, digest and download URL remained unchanged. The live accepted feed and all hosted browser/firmware bytes were verified. The released companion's own update check offers 0.3.1 to an older installation and reports 0.3.1 as current; older previews are excluded from current-download selection. No rebuild or asset replacement was performed.

[Cleanup verification](qa/2026-12-03-cleanup.json) records the current automated results, exact recovery/package checks and Windows launcher-policy limitation. Native/physical Mac acceptance remains separate.

## Release checklist

### Windows and Ubuntu candidates

[0.3.3 results](qa/native-companion-0.3.3.json) record Windows Codex activity over USB and previously paired Bluetooth, active and paused Windows rollback, and cold activation from both hook commands on Windows and Ubuntu. The owner approved publication on the main setup page after code review and waived the outstanding tests for 0.3.3. The record lists the remaining scenarios.

Use the exact wheel in a regular interactive Windows 11 x64 or Ubuntu Desktop 26.04 x64 login. The automated installed-wheel smoke exercises disposable agent configuration, native activation, idle exit, cold hook replay, pause/resume and uninstall. Run `host/tests/native/smoke_desktop_demand.py WHEEL` with the Python 3.14 interpreter of a tool environment installed from that same wheel. Allow at least one full idle grace period.

1. Connect the USB pet and select Codex in Connections. Review the hook in Codex. Close the setup windows, let the companion rest, and send a prompt in a new local chat. Confirm that the pet acknowledges the scene and tap it to verify the chat. Repeat with Claude Code, recording the exact CLI, desktop or editor client used.
2. Select Go wireless and complete native pairing. Check USB → Bluetooth → USB, battery operation, suspend/resume and the first hook after a fresh login. On Ubuntu, verify normal-user access to the serial device and Bluetooth HID or GATT. The packaged `70-agent-pets-hid.rules` grants the active seat access specifically to the pet's Bluetooth HID interface.
3. Enter Web setup, use the bundled offline updater, and return to the same enrolled unit. Exercise interrupted upgrade, rollback, retained pause, idle exit and uninstall with a delayed hook.

Record each platform separately, including OS, wheel SHA-256, agent versions, observed transport and physical results. Keep it on its preview channel until its checklist passes.

### Existing Mac and release checks

- Verify dependency closure, wheel/sdist installs, both real installed hook command forms and packaged artwork/offline assets. Preserve unrelated hook groups.
- Exercise upgrade from the current preview, interrupted setup, retained pause, rollback, recovery journal and uninstall/delayed-hook gates. Confirm no companion process at rest and first-hook launch after logout/login, sleep/wake and parking budgets.
- Audit all 35 Monke poses without rewriting reviewed bytes; regenerate the pack and temporary device artwork in isolation and confirm Monke is present.
- Build firmware and inspect the maker recovery archive: readable matching instructions, current bootloader/partition assets, and exact known-good app-image SHA.
- Run foreground browser, website fixture, protocol/negative-transfer tests and deployment-dispatch checks. Record that browser demand-restart rediscovery remains deferred.
- On the target managed Mac, use the exact candidate package/firmware. Exercise Claude Code, USB/wireless/native permissions, transport switches, offline Chrome update, Done/enrollment, sleep/logout recovery, maintenance and zero idle process. Record the supplied platform details and explicit coverage limits. Recording the Chrome version is optional. The maker deferred Codex hardware testing on the Mac. Windows has its own checklist above.
- Demonstrate battery-fitted assembled-case BOOT/RESET recovery and both management-capable slots. USB removal is not a battery-powered reset.
- Promote only the exact accepted artifacts. Do not substitute foreground tests, Intel/ARM CI or an older user report for physical acceptance.

The public [preview checklist](../site/test/checklist.html) is for manual testing. Keep its release selection driven by immutable release metadata rather than old pinned candidate commands.

## Deferred browser work

Companion-aware launcher, automatic rediscovery across demand-worker ports, appearance continuity, built-in Monke parity and real on-demand browser acceptance are deferred. Current behavior and profile boundaries are explicit in [architecture](architecture.md#browser-habitat-boundary).
