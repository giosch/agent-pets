# Companion installation and releases

Recipients start at [pets.giosch.com](https://pets.giosch.com/) in Chrome. The page supplies a copyable, version-pinned uv command with the wheel SHA-256. Setup requires uv and Python 3.14 on Apple-silicon macOS 15+, Windows 11 x64, or Ubuntu Desktop 26.04 x64. Ubuntu users who need device access can download the active-seat udev rules from the setup page.

## Maintenance

Windows 11 x64 and Ubuntu Desktop 26.04 x64 have separate candidate feeds under `/platforms/windows-x64/` and `/platforms/ubuntu-26.04-x64/`. The preview page offers the platform's PowerShell or POSIX command when a candidate has been published. Both require uv and Python 3.14. A normal installation checks only its own accepted feed. Existing Mac clients continue to read the original endpoints.

For a desktop-only release, use `package_companion.py finish --desktop-only` with the original wheel and firmware. Publish the matching GitHub assets as a prerelease, then pin each approved platform's version and SHA-256 in `tools/accepted_desktops.json`. Pages generates the main Windows and Ubuntu feeds from these pins and keeps the Mac feeds independent.

`agent-pets setup` provisions a persistent, versioned environment. Connections configures either agent and guides explicit wireless consent/native pairing. `settings` opens Connections, `status` is read-only, `pause` prevents activation, `resume` enables it, `retry` repairs activation, `rollback` restores the previous installed runtime, and `uninstall` removes the companion/hooks while retaining preferences/bonds. Hook repair stays in Connections. `web-setup` serves the identical bundled updater offline for fifteen minutes.

`update --check` reads the accepted feed without installing or waking the worker. `update` pins one selected wheel URL/hash through the full upgrade; no automatic downgrade or preview update is offered. Offline/feed failure leaves the installed runtime unchanged. Settings/update buttons copy explicit Terminal commands. New environments are self-tested before quiescing activation and switching the stable pointer. Failure or interrupted maintenance restores the previous pointer, launchers and owned hook groups. Paused state is retained.

Existing installed paths, label and ownership markers deliberately retain historical gift strings; see [architecture](architecture.md). They are current installation identity, not compatibility aliases. Old preflight, DMG, packaged-desktop and gift-command aliases are retired. Standalone browser commands remain separate.

## Matching release artifacts

Agent Pets 1.0.0 uses one version for the companion wheel/source distribution, firmware and versioned browser updater. Build and verify the final version-stamped bytes before acceptance. A test firmware image with a different embedded version or build identity is evidence for its source behavior, not a byte-identical substitute for the release image.

1. Change the package version in `pyproject.toml` before publishing changed release bytes. Every published version has immutable assets.
2. Companion release CI builds the pinned S3 image using `tools/build_firmware.py`. `tools/package_companion.py prepare` stages the matching firmware and browser updater into the package before the wheel build. `finish` verifies byte identity and produces the descriptor, checksums, browser ZIP and maker recovery ZIP. The same staged assets belong in the source distribution.
3. Run Python tests, foreground browser acceptance, website browser/protocol checks, package installation checks, and native Mac lifecycle/HID teardown smoke checks. Intel native CI is separate from target Apple-silicon and physical device acceptance. Optional ARM runner coverage must not gate all progress on runner availability.
4. `companion-vX.Y.Z` tags build/publish immutable **previews**. Physical acceptance must cover those exact bytes before promoting that same release to accepted; do not rebuild during promotion.
5. Publication explicitly dispatches `site-pages.yml` from `master`. The website refresh router also dispatches it after human promotion. The workflow token's publication does not automatically trigger another workflow. The site builder selects accepted/candidate descriptors from GitHub release state and extracts matching versioned Web assets. Verify live metadata and full byte digests before handover.

The release packager retains the pinned known-good app-only recovery baseline; [maker recovery](recovery.md) explains its limits. [Acceptance](acceptance.md) records remaining physical checks. Original upstream `v*`, desktop and DMG release workflows are retired; keep their Git history rather than a second release process.
