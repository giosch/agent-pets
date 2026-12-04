# Acceptance and remaining work

## Recorded evidence

Managed Apple-silicon Mac installation, real USB/wireless agent activity, closed setup windows and sleep/wake passed by maker report on 2026-12-03. Later Web ownership, demand lifecycle and a6 cable-switch/Pause/Resume checks also passed by report. These establish those candidates' behavior, not acceptance of subsequent builds.

[Firmware hardware evidence](firmware-update-qa.md) and [machine-readable reports](qa/) record interrupted/bad transfer rejection, lost acknowledgements, both slots, explicit rollback, preferences, offline browser cache and Mac reported updates. The baseline image is preserved under `firmware/recovery/es3c35p-ab4m-v1`.

[0.3.0 preview evidence](qa/2026-12-03-companion-release.json) records automated/browser/native Intel checks and exact hashes for the older preview. [0.3.1 preview evidence](qa/companion-0.3.1.json) records the current refactored package, published by the version-tagged release workflow on 2026-12-04. Build/package, browser and native Intel Mac checks passed. Published wheel/source-distribution assets, firmware, recovery baseline and live website bytes were verified; 0.3.0's versioned setup URL remains available. The maker reported the Mac checklist successful for Claude Code on 2026-12-04: installation and Connections, rollback/reinstallation and retained pause, matching offline firmware update with retained preferences/pairing, and Claude Code over USB/Bluetooth with closed setup windows and idle shutdown. The maker clarified that Codex was not installed or tested on this Mac; its hardware testing is deferred to a future Windows companion and is outside this release's acceptance scope. This is physical acceptance by user report, separate from CI. Battery-fitted assembled-case recovery and both-slot handover checks remain pending. Chrome version is intentionally unrecorded; exact wireless backend and individual CLI/editor client variants remain unrecorded. Neither preview is a promoted release.

[Cleanup verification](qa/2026-12-03-cleanup.json) records the current automated results, exact recovery/package checks and Windows launcher-policy limitation. Native/physical Mac acceptance remains separate.

## Release checklist

- Verify dependency closure, wheel/sdist installs, both real installed hook command forms and packaged artwork/offline assets. Preserve unrelated hook groups.
- Exercise upgrade from the current preview, interrupted setup, retained pause, rollback, recovery journal and uninstall/delayed-hook gates. Confirm no companion process at rest and first-hook launch after logout/login, sleep/wake and parking budgets.
- Audit all 35 Monke poses without rewriting reviewed bytes; regenerate the pack and temporary device artwork in isolation and confirm Monke is present.
- Build firmware and inspect the maker recovery archive: readable matching instructions, current bootloader/partition assets, and exact known-good app-image SHA.
- Run foreground browser, website fixture, protocol/negative-transfer tests and deployment-dispatch checks. Record that browser demand-restart rediscovery remains deferred.
- On the target managed Mac, use the exact candidate package/firmware. Exercise Claude Code, USB/wireless/native permissions, transport switches, offline Chrome update, Done/enrollment, sleep/logout recovery, maintenance and zero idle process. Record the supplied platform details and explicit coverage limits. Codex hardware testing and the Windows installed companion are deferred by the maker; Chrome version is not a release gate.
- Demonstrate battery-fitted assembled-case BOOT/RESET recovery and both management-capable slots. USB removal is not a battery-powered reset.
- Promote only the exact accepted artifacts. Do not substitute foreground tests, Intel/ARM CI or an older user report for physical acceptance.

The public [preview checklist](../site/test/checklist.html) is for manual testing. Keep its release selection driven by immutable release metadata rather than old pinned candidate commands.

## Deferred browser work

Companion-aware launcher, automatic rediscovery across demand-worker ports, appearance continuity, built-in Monke parity and real on-demand browser acceptance are deferred. Current behavior and profile boundaries are explicit in [architecture](architecture.md#browser-habitat-boundary).
