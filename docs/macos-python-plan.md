# On-demand Python companion: accepted implementation plan

Accepted 2026-12-03, reviewed with Astra. Target: Apple silicon, macOS 15+,
Codex and Claude Code CLI plus desktop/editor clients. The maker's managed Mac
reports macOS 27.2.1, arm64, existing Homebrew uv 0.13.9 and Python 3.14.
The unsigned DMG is blocked there with no Open Anyway exception. No paid
Developer Program membership, security-policy changes, sudo, curl-piped shell
installer, or permanently open Terminal/browser is part of this direction.

## Acceptance gates and current status

1. **Managed Mac: passed by user report, 2026-12-03.** Python candidate 0.2.0a1
   installed and Connections opened. Following the USB, real agent event, wireless,
   closed Terminal/browser and sleep/wake instructions, the maker reported that
   everything worked flawlessly. The welcome banner remained because Finish was
   deliberately disabled. Existing uv 0.13.9, Python 3.14, macOS 27.2.1, arm64.
   Crash diagnostics later identified model Mac17,9 and Python 3.14.10.
   Chrome version and exact Bluetooth backend remain unrecorded;
   cold first-hook launch and expiry are separate lifecycle acceptance items.
2. **Web ownership prototype: passed by user report, 2026-12-03.** After installing
   candidate 0.2.0a3 with firmware 0.2.2, the maker reported that the Mac Chrome
   Connect/settings/Done/live pet/banner test all works. [Evidence and remaining checks](web-setup-prototype.md).
   Browser update failure cases and exact Mac model/Chrome version remain separate.
3. **On-demand Mac test: passed by user report, 2026-12-03.** After finding
   Connections behind the welcome tab, the maker reported that all five steps
   on the test page worked with candidate 0.2.0a4 and firmware 0.2.2: real Codex
   and Claude Code activity over USB and Bluetooth, closed setup windows,
   sleep/wake, idle shutdown and first-hook restart, pause/resume. Native Intel
   launchd smoke and 110 Python plus 8 protocol tests passed for that artifact.
   Chrome version, explicit client-variant coverage, logout/login,
   upgrade/rollback/uninstall and fault tests remain separate checklist items.
   [Current checklist](mac-lifecycle-qa.md).
4. **Firmware hardware and background cache checks passed, 2026-12-03.** The
   production browser protocol over a real USB adapter rejected bad/interrupted
   transfers, confirmed updates through both slots with lost ACKs, verified
   explicitly acknowledged failed-startup rollback, and preserved preferences.
   Both slots then booted the pinned 0.2.2 baseline. Hidden-browser offline reload
   and image validation passed after stopping the origin server. The maker then
   reported that all Mac browser steps passed: offline Chrome update to 0.2.4,
   confirmation after reboot, Done, both agents and Bluetooth reconnect without
   re-pairing. Closing the actual Mac browser tab during a transfer also passed
   by user report: firmware stayed on 0.2.4 and no automatic reflash started.
   [Evidence and remaining checks](firmware-update-qa.md).
   A subsequent USB plug-in while Bluetooth was connected coincided with a
   Python shutdown crash. Its HID manager cleanup stack matches initialization
   on a disposable executor's CFRunLoop. Candidate 0.2.0a6 moves native discovery
   to the main thread. Native Intel cleanup/lifecycle checks passed. The maker
   then reported all a6 cable-switch checklist steps passed on the managed
   Apple-silicon Mac, including Bluetooth/USB handoff without another crash.
   The checklist included repeated switches, sleep/wake and Pause/Resume.
   The exact Bluetooth backend and Chrome version were not supplied.
5. **Handover: pending.** Real events from both agents/client types, USB/wireless,
   offline updates, no idle process, sleep/logout recovery, and battery-fitted
   assembled-case physical recovery. Promote the exact accepted artifacts.

The historical a1–a3 preflight is deliberately **not the final lifecycle implementation**. Its
separate job is explicitly kickstarted on demand, has no automatic restart
condition, uses a separate profile/runtime, and ends after 15 minutes. It cannot
change login startup, uninstall the desktop app, finish hardware setup or flash
firmware. Test-only cleanup leaves its diagnostic profile but removes its runtime.

## Production lifecycle

- One shared companion per user. First hook registers a launchd job stored outside
  automatic login discovery. QueueDirectories demand; no RunAtLoad or unconditional
  KeepAlive. No companion process or polling at rest.
- Short hooks normalize and durably enqueue before requesting wake. A producer/exit
  gate plus singleton worker lock closes enqueue/start/shutdown races. Failed first
  registration preserves events for later demand. Private authenticated loopback
  control is retained; the public website does not access it.
- Any hook reconciles all sessions, but refreshes only its own session's evidence.
  Explicit end or exact owner exit releases a session. A verified dedicated owner
  pins a quiet session. Shared IDE process existence does not prove a chat is open.
- Unverified sessions park after **5 awake minutes ready** or **60 awake minutes
  working/waiting**. Preserve pending state; any valid later event may restore the
  same pet. Sleep, browser polls, heartbeats and unrelated sessions do not reset
  these budgets. Park prior-login state before publishing.
- After the final hold ends, use **60 seconds** grace and a final locked check,
  acknowledge intentional rest, close all handles and exit. Missing hardware does
  not extend lifetime. Retain USB preference and stable HID/GATT fallback until
  disconnect; send a fresh snapshot after connecting/switching.
- Three unhealthy starts per five minutes; ten-second throttle; 20-second local
  control/inbox readiness deadline. Preserve ingress and stop retry loops. Explicit
  retry or fresh demand after cooldown recovers. No permanent external watchdog:
  silent native hard hangs may wait for another hook or explicit command.

## Website and device ownership

- First welcome enters Web setup. Subsequently: pet Settings -> Web setup ->
  pets.giosch.com in Chrome -> Connect -> configure/update -> Done.
- Persist management mode and restart with a distinguishable USB product string,
  keeping VID/PID/unit identity. Companion excludes that identity before opening;
  firmware rejects live USB/Bluetooth scene writes. Hooks may continue aggregating.
- Preserve management through OTA boot/verification. Done returns to normal USB;
  active companion restores a full snapshot. Safe on-device exit covers an abandoned
  tab. Intentional rest is separate from unexpected disconnection.
- Capability-negotiate role, existing device settings, Web setup completion and
  intentional rest. Preserve scene framing and existing fw_begin/chunk/finish/abort.
- One recipient updater, implemented in browser JS using safe existing A/B OTA,
  never erase-first ROM flashing. Validate full size/SHA/model/layout first;
  confirm same unit and expected build afterward. No false success or auto-reflash.
- Release versioned UI/manifest/image together on Pages and cache as an offline
  bundle. Bundle identical assets in Python for optional local static serving after
  cache eviction; this is the same updater, not a localhost bridge.

## Setup, maintenance and compatibility

- One version-pinned uv command starts setup, using existing Python 3.14 with
  binary USB/Bluetooth dependencies. Stable launcher/hook paths and versioned
  runtime environments; no hook paths into disposable uvx cache.
- CLI installs/repairs hooks while preserving unrelated configuration and guiding
  client approvals. A **15-minute** onboarding hold waits for verified normal USB
  after website Done. One pet or explicit selection; confirmed enrollment and
  wireless consent before unplugging. No silent unit substitution or bond erasure.
- Stage/check upgrades, quiesce activation, switch atomically, roll back on failure,
  restore demand. Keep lifecycle side metadata compatible with old session readers.
  Pause blocks wake; uninstall gates delayed hooks before removing owned resources.
- Preserve other desktop-channel behavior. No accounts, telemetry or custom backend.
- If managed-Mac access or Web ownership fails, stop and revisit that mechanism.
  Working USB, Bluetooth, both coding agents and safe ordinary updates remain required.

## Remaining work after the a6 Mac pass

The core USB/Bluetooth, first-hook lifecycle, browser ownership, offline update,
interrupted browser transfer and native-cleanup retest have physical acceptance
by maker report. Existing automated race/failure coverage is not missing work;
the remaining manual tests below establish behavior on the recipient platform.

Release work:

- Replace the root site's obsolete DMG/login-startup instructions with the Python
  setup command, current browser device management and brief troubleshooting.
- Finish the recipient release pipeline: stable-version acceptance, pinned
  companion/browser/firmware assets, matching release metadata/checksums and
  website download command. The Python bundle still carries baseline 0.2.2 while
  the tested public QA update offers 0.2.4; choose one final matching release.
- Provide a clear companion update/repair/rollback path. The current CLI supports
  these maintenance operations, but the on-demand Connections UI hides the old
  desktop update checker and the public instructions still target test releases.
- Consolidate recipient/maker documentation, recovery files and artifact/version
  records; remove obsolete prototype instructions from the final flow.

Remaining validation:

- Fresh Mac account/first Bluetooth permission and enrollment using final assets;
  record Chrome version and the working HID/GATT backend.
- Logout/login and full Mac reboot: no automatic idle worker, first-hook wake,
  and no resurrection of stale sessions.
- Actual maintenance while active/paused, explicit release rollback, failed
  upgrade, uninstall/reinstall and delayed hooks; preserve unrelated agent hooks.
- Explicit Codex/Claude CLI and intended desktop/editor coverage; multiple chats,
  approval waits, cancellation, missing ends, long quiet/working sessions and
  session restoration after parking. Unit tests cover the lifetime rules.
- Hardware Bluetooth off/on, pet power cycles, missing display and native
  HID/GATT fallback; worker crash/queued replay and shutdown races have automated
  coverage but still benefit from a target-Mac fault/stress pass.
- Browser-cache eviction followed by offline use of the identical locally served
  bundle; distinguish this from the already passed cached offline update.
- Existing runtime behavior after Python/uv upgrades, including repair if the
  underlying interpreter moves.
- Working-day/overnight soak, battery charging/runtime/low-power behavior and
  assembled-case physical recovery with the battery fitted.
- Final known-good firmware booted in both slots after the interrupted-transfer
  test; remove test pairings/activity, restore intended artwork/preferences and
  welcome mode, and smoke-test the exact promoted recipient assets.

Optional later improvements are easier diagnostics export, companion update
notifications, equivalent Windows on-demand installation, and additional display
modes. These are not new acceptance requirements for this single gift. The USB
Chrome invitation remains optional under the accepted touchscreen-address fallback.
