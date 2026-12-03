# On-demand companion: Mac QA

Gate 3 of the [accepted plan](macos-python-plan.md). Candidate **0.2.0a4** replaced
the 15-minute preflight with the gift's on-demand lifecycle. Firmware was
**0.2.2 web-prototype-3** for that gate; the subsequent browser tests reached
**0.2.4 web-update-qa-2**. Leave firmware unchanged for the companion retest.
Final recipient promotion still follows.

On 2026-12-03 the maker reported that all five steps on the a4 test page worked:
USB/Bluetooth activity from both agents, closed setup windows, sleep/wake,
idle exit and first-hook restart, and pause/resume. This does not claim that
the additional maintenance/client-variant checks below have been completed.

## Companion commands

Starting with 0.2.0a5, the public commands are `agent-pets setup`, `agent-pets
settings`, `agent-pets status`, `agent-pets pause`, `agent-pets resume`,
`agent-pets retry`, `agent-pets rollback` and `agent-pets uninstall`. Existing
commands using the old `gift` namespace or `setup --gift` remain accepted as
compatibility aliases. Installed hooks and runtime paths keep working.

## Install and connect

Use [the Mac test page](https://pets.giosch.com/test/?v=0.2.0a6#usb-reconnect) in Chrome. Its Copy
install command pins the wheel and SHA-256. The current HID cleanup fix is
**0.2.0a6**; the five-step physical Mac test passed with **0.2.0a4**. Install the
version on the page before using its copied controls.

## Native crash and cable-switch retest

The maker reported that closing Chrome during a transfer safely retained firmware
0.2.4 without an automatic update restart. Separately, plugging USB into a pet
connected over Bluetooth coincided with a Python crash. The supplied report shows
Python 3.14.10, Mac17,9, macOS 27.2.1, and `hid_exit` calling IOHIDManager cleanup
at interpreter finalization, 30 seconds after wake. It does not show why the
worker exited. The binding initializes the macOS manager at import on the
current thread's run loop; initializing it in the disposable executor matches
that cleanup failure. [Binding source](https://github.com/trezor/cython-hidapi/blob/0.15.0/hid.pyx),
[macOS manager source](https://github.com/libusb/hidapi/blob/hidapi-0.15.0/mac/hid.c).

Candidate **0.2.0a6** initializes and enumerates HID on the active worker's main
thread. Its existing async executor opens, sends and closes device handles.
Stopping cancels queued discovery; no extra worker is left at rest. The legacy
standalone display command also initializes discovery on its main loop.

- [x] Install a6; verify a real coding event over Bluetooth.
- [x] While Bluetooth works, plug USB in and verify USB activity. Unplug and
      verify Bluetooth returns. Repeat three times, including sleep/wake.
- [x] Pause: clean shutdown without a Python crash. Resume: events return over
      Bluetooth without pairing again.

Passed by maker report, 2026-12-03: all steps worked and USB/Bluetooth switching
did not crash Python again. HID/GATT backend and Chrome version were not supplied.
Normal idle exit already passed with a4; repeat it on the final promoted build.

This changes companion code only; no firmware transfer is needed.

## Full checklist

- [ ] Record Mac model/chip: ______ macOS: ______ Chrome: ______ Python: ______.
- [ ] Connect USB, copy/paste the command into Terminal and press Return. No sudo,
      development tools, app exception or Python download should be necessary.
- [ ] Connections opens and identifies the on-demand companion. Existing selected
      agent integrations, enrolled pet and wireless preference migrate from the
      preflight. Connect any missing agent and follow its approval instructions.
- [ ] Confirm the same pet's unit ID and USB connection. If it is in Web setup,
      use [display settings](https://pets.giosch.com/device/releases/web-prototype-3/)
      and Done first. Confirm the normal pet screen has no welcome banner.
- [ ] Send real prompts in Codex and Claude Code; check both pets/activity.
- [ ] Choose Go wireless, finish macOS pairing/permission if requested, and verify
      the enrolled pet before unplugging USB. Send another real prompt in each
      agent over Bluetooth.
- [ ] Close the setup Terminal window and Chrome; keep the agent's own client or
      terminal open. New real agent events must still reach the pet.
- [ ] Sleep/wake with a session open; confirm new events and wireless reconnection.

Setup has a bounded 15-minute hold. Verified normal USB enrollment ends that hold
early. Opening Connections later uses a separate bounded 15-minute settings hold;
its Finish action ends it once the enrolled pet is verified. Browser polling does
not keep a session alive. The public website uses USB directly and never contacts
the local companion.

## Idle exit and first-hook restart

Close dedicated **CLI** agent sessions, finish any settings hold, then wait at
least **60 awake seconds**. Use Copy status command on the test page: it must
report `running: false` without starting the companion. Activity Monitor must
show no Agent Pets worker or helper. The pet should show calm standby.

- [ ] Start a fresh Codex CLI session and send a prompt with the setup window and
      browser closed. The first hook wakes the installed companion and the pet.
- [ ] Close it, wait for standby, then repeat with Claude Code.
- [ ] Start both agents together; both appear without duplicate delivery. End one;
      the other stays active. End both and verify idle shutdown again.
- [ ] Repeat real events using the desktop/editor clients you intend to gift.

A shared editor process does not prove that an individual chat is still open.
Without an explicit end or verified dedicated owner, ready chats park after
**5 awake minutes**, working/waiting chats after **60 awake minutes**, followed
by the 60-second grace. Sleep does not use this budget. A fresh event for the
same chat restores its preserved state; unrelated chats cannot extend its timer.

## Pause, recovery and maintenance

The test page copies commands; there is no need to type installation paths.
Use **Pause** while a coding session is active, then send another prompt.
The worker must stop, and further hooks must leave it stopped. Use **Resume**
and a new real prompt to restore activity. Also exercise the Connections Pause
button followed by the copied Resume command.

- [ ] Repeat the pinned install command while paused. Setup preserves pause and
      preferences; Resume still works afterward.
- [ ] Re-run setup while active. Existing hooks and unrelated hook entries remain,
      the old runtime stops before the successor takes ownership, and real events
      continue. Same-version reinstall does not erase the previous-release pointer.
- [ ] Log out/in. No worker starts merely from login; the next agent hook restores
      operation and prior-login sessions are parked before the first scene.
- [ ] Use Uninstall only at the end of testing. It removes Agent Pets' job/runtime
      and owned hooks. Delayed hooks must not restart it. Preferences and bonds stay.

`agent-pets retry` repairs a failed activation without changing a deliberate pause.
Three unhealthy starts trip the restart circuit and keep queued events. A fresh
substantive hook after the five-minute cooldown or explicit retry can recover.
There is no permanent watchdog for a native-library hang after startup.

The copied status report includes running/paused state, installed runtime/version,
readiness/generation and activation error/log location. It excludes prompt text.
Report which transport and client was used when a failure occurred.

## Automated evidence and limits

Native launchd smoke on an available **Intel** macOS runner passed for the exact
published commit `c40e53f26ad2ea07c24381116d63355ef157a812`: actual launchd PID and installed
runtime, custom hook profile paths, default 60-second idle exit with no display,
no remaining process group, pause/resume including browser Stop, failed-upgrade
compensation, three missing-interpreter attempts with retained backlog, and retry
replay. [CI run](https://github.com/giosch/agent-pets/actions/runs/47145038703).
The same build passed **110 Python tests** and **8 browser protocol tests**.
The wheel SHA-256 is
`173a118559a112b15c8cfe3982745ffd2723be7c41166554f2e585e2a1d702b8`.
[Published artifact and reports](https://github.com/giosch/agent-pets/releases/tag/gift-test-python-v0.2.0a4).

Candidate **0.2.0a5**, commit `dcd5a37ec653aad19ba97435793a22abc6bc46be`, adds
the direct CLI commands and opens Connections after the welcome page. Native
Intel smoke passed using the actual public CLI for pause, resume, retry and
uninstall, plus the same lifecycle/failure checks above.
[CI and native report](https://github.com/giosch/agent-pets/actions/runs/47149764201).
Its SHA-256 is `0ddf4982a8776f10175838578b9b3d7df342fe61ecc1795a30a4ce5b4a0ba279`.
[Current artifact](https://github.com/giosch/agent-pets/releases/tag/gift-test-python-v0.2.0a5).
Physical acceptance is recorded for a4; the cleanup release is a separate build.
The ARM job in this run ended cancelled before executing any steps; the passing
Intel smoke report is not an ARM CI result. The final target-Mac check remains
manual.

Candidate **0.2.0a6**, source `161a6ea3cc7ba7c036dd348d9912c0cc811a4b25`, passed
the Python 3.14 package checks and native Intel launchd lifecycle smoke. Its actual
installed environment used hidapi/native library **0.15.0** and Python **3.14.7**.
Five fresh Mac subprocesses each performed three real filtered HID enumerations,
joined their async executor threads, and exited naturally without a native crash.
This is not a physical handoff test or an Apple-silicon CI result; the target ARM
job was still queued at publication. Windows checks passed **133 tests**, with
one platform-specific skip.
[CI](https://github.com/giosch/agent-pets/actions/runs/47184945213),
[wheel and native reports](https://github.com/giosch/agent-pets/releases/tag/gift-test-python-v0.2.0a6).
Wheel SHA-256: `2fb47bbfd4762b917aa130001e92f80e60b948b3a22002c2f58ae78b18d4ddd4`.

That Intel result does **not** establish Apple-silicon native library compatibility,
physical USB/Bluetooth or managed-Mac permissions. The manual checks above and the
target runner's result are recorded separately. The five-step Mac test is accepted
by user report; the additional lifecycle/maintenance checks remain open.
