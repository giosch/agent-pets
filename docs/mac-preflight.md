# Managed-Mac Python feasibility test

Historical checklist for candidates a1–a3 (gates 1 and 2, accepted by user report).
The current lifecycle candidate uses [the gate 3 checklist](mac-lifecycle-qa.md).

This is gate 1 of the [accepted plan](macos-python-plan.md), not the finished gift.
It uses Python 3.14, one persistent versioned venv, a separate local profile, and
an explicitly demand-started launchd job. It makes no Gatekeeper changes and has
no login registration or automatic restart loop. The trial is capped at 15 minutes.
Firmware updates and Finish setup in Connections are deliberately disabled.
With management-capable firmware, finish display setup using Done on the website.
Gate 1 was accepted by user report on 2026-12-03; see the plan for remaining gates.

## Install the candidate

Close other Agent Pets hosts and serial monitors first. Connect only this pet.
Use the Mac's existing uv and ordinary CPython 3.14; no extra Python is required.

Use the **Copy install command** button on the [Mac test page](https://pets.giosch.com/test/).
The exact command also appears in INSTALL.txt on its linked test release.
It pins the exact wheel's SHA-256 both during download and runtime provisioning.
Do not execute INSTALL.txt as a script; paste its command into Terminal.

The command is PATH-independent after installation. The setup command opens
Connections in Chrome. It installs its own native dependencies in the marked
preflight venv; it does not install an application bundle or replace a normal
Agent Pets installation. The runtime checks that its PID matches the loaded
launchd job before claiming background startup succeeded.

## Manual Mac checklist

Record Mac model/chip: ______  macOS: ______  Chrome: ______  Python: ______

- [ ] Candidate installed without administrator access, compiler, extra Python,
      security-setting changes, or an app-opening exception.
- [ ] Connections opened and reports the bounded managed-Mac feasibility test.
- [ ] With USB connected, device identity appears. Send a new prompt from each
      agent after Connect/approval in its row. Confirm current events and pet updates.
- [ ] Choose Go wireless, complete macOS Bluetooth pairing and any permission
      prompt. Disconnect USB; send another real event from each agent.
- [ ] Close Chrome and Terminal. Send real prompts; confirm Bluetooth still works.
- [ ] Sleep/wake the Mac during the window; confirm new events reach the pet.

To test a cold first-hook launch, reopen Terminal and run:

```sh
"$(uv tool dir)/agent-pets-habitat/bin/agent-pets" mac-preflight arm
```

This stops the old worker, registers a fresh 15-minute window, and leaves no worker
running. Close Terminal and send an agent prompt. Check the display. Diagnostics
for this new window intentionally do not reuse earlier transport/event evidence.

- [ ] A real hook starts the companion with Terminal closed; both agents work.
- [ ] After expiry the process is gone and hooks no longer collect test events.

## Diagnostics and cleanup

```sh
"$(uv tool dir)/agent-pets-habitat/bin/agent-pets" mac-preflight status
```

Paste that report. It includes current-window USB/HID/GATT acknowledgement times,
agent event kinds/times, native runtime path and PID, verified launchd ownership,
and local log path. It does not record prompts or command contents. Import success
and OS pairing alone do not count as a successful device test.

Use `mac-preflight open` to reopen a still-active test, or rerun `setup --preflight`
after expiry. Use `mac-preflight stop` to disable it immediately. To remove the
test's own hook commands, loaded job and marked runtime:

```sh
"$(uv tool dir)/agent-pets-habitat/bin/agent-pets" mac-preflight remove
```

The diagnostic profile under `~/.agent-pets/mac-preflight` is retained with a disabled
marker, so delayed hook processes cannot restart activity collection. Pairing bonds
and the display's preferences remain intact. This is a prerelease candidate, not an
advertised normal gift release. Web ownership has its own hardware acceptance gate.
