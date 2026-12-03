# Agent Pets Companion releases

The recipient starts at **https://pets.giosch.com/**. Setup and upgrades use one
copyable, version-pinned uv command. Existing uv, Python 3.14 and Chrome are
required on Apple-silicon macOS 15+. There is no unsigned app, login service,
downloaded shell script or public-website-to-localhost bridge.

## Companion maintenance

In Connections, **Check companion updates** reads the accepted release feed only.
A newer release exposes **Copy update command**. Paste it into Terminal; the
existing transactional setup provisions and checks the new runtime before
quiescing activation and changing the release pointer. Failure restores the prior
runtime/pointer/hooks. Paused state, preferences, bonds and selected integrations
are retained. A package bootstrap update can remain installed even if runtime
activation rolls back; the stable device-owning runtime still points at the old
release and the current bootstrap can retry setup or rollback.

`agent-pets update --check` checks without installing or starting the worker.
`agent-pets update` performs the same pinned upgrade explicitly from Terminal.
It fetches a release once and retains that exact URL/hash throughout the command.
It never downgrades automatically or offers a preview. An unavailable feed leaves
normal installed operation unchanged. A new install or same-version reinstall
can also use the website command.

The website and Connections copy commands for settings, status, pause, resume,
retry, rollback, offline display setup and uninstall. **Retry/Repair** repairs
activation; agent hook repair remains in Connections. Rollback restores the
previous installed runtime and its compatible lifecycle metadata. Uninstall
removes only Agent Pets resources and keeps saved preferences and bonds.

## Display settings and firmware

Settings → Web setup on the pet reserves USB for Chrome. The website's
`/device/` entry opens the versioned browser bundle from the same companion
release. Browser settings/update behavior, safe A/B transfer and reboot
verification are unchanged. The wheel contains identical browser files and
firmware. `agent-pets web-setup` serves that bundle locally for 15 minutes after
cache eviction or when GitHub is unavailable; keep the Terminal until Done.

## Build, acceptance and promotion

1. Change `pyproject.toml` to the next stable version and commit all release code.
   A branch run of **Companion release** builds and checks without publishing.
2. Push a matching `companion-vX.Y.Z` tag. The workflow compiles firmware using
   pinned tools/libraries and the exact source SHA. It verifies all firmware and
   browser bytes inside the built wheel. Assets include the wheel, companion
   metadata, firmware/metadata, complete browser ZIP, maker recovery ZIP,
   installation command, checksums and native test evidence.
3. Build, isolated desktop/mobile browser tests and Intel Mac lifecycle checks
   must pass before publishing an immutable prerelease. Optional ARM CI can be
   requested with the manual workflow's Apple-silicon input when runner capacity
   is available; it does not hold up the preview by default. ARM CI is separate;
   inspect any actual ARM failure. CI does not establish hardware or managed-Mac
   permission acceptance. The preview is available at `/?preview=1`; the short
   physical test is `/test/checklist.html`.
4. Record the exact wheel SHA, firmware SHA/build, Mac model, macOS/Chrome/Python,
   real device results and limitations. Promote that exact prerelease on GitHub
   by clearing **Set as a pre-release**, retaining its tag/assets. Do **not** make
   it the repository-wide latest release: the signed desktop channel is separate.
5. Publication explicitly dispatches Pages because normal events from GitHub's
   workflow token do not start a second workflow. Human promotion also triggers
   the website refresh router, which dispatches Pages from the permitted `master`
   branch. Release tags are not deployment branches. The Pages workflow rebuilds accepted and
   candidate feeds from GitHub release state. A manual Pages run is also available.
   Verify the live command, metadata and firmware digests before handover.

Release assets are immutable after publication. If code or bytes change, use a
new version. The bootstrap permits stable and preview package versions for
explicit installation; the automatic update feed accepts stable releases only.
The old unsigned DMG workflow remains manual-only for historical use.

Physical recovery and baseline provisioning are in [maker handover](gift-handover.md).
The full acceptance backlog is in [the tracked plan](macos-python-plan.md).
