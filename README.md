<p align="center"><img src="assets/app-icon.svg" width="96" alt="Agent Pets"></p>

# Agent Pets

An animated desk companion for local Claude Code and Codex sessions, running on an **ESP32-S3 touchscreen**. Each chat gets a pet; its activity, helpers, approvals, questions, and finished turns appear in a quiet habitat. Tap a pet to identify its session. Optional spoken status, brightness, Eco mode, and battery settings live on the device.

The supported board is the **LCDWIKI ES3C35P**: 3.5-inch 320×480 ST77922 QSPI touch display, 16 MB flash, and 8 MB OPI PSRAM. Agent Pets renders in landscape at 480×320. Clawd, Patch Fox, and Monke share selectable scenery.

[Print or rework the desk enclosure](hardware/desk-wedge/README.md) using the case models, hardware dimensions, and assembly guide.

## Set up your computer and pet

Open **[pets.giosch.com](https://pets.giosch.com/)** and select your platform to see installer availability and prerequisites. Use **[preview setup](https://pets.giosch.com/test/)** to try the latest test candidate.

1. Run the setup command for your platform. In Connections, choose your coding agent and review its hooks if prompted.
2. Plug in one pet with a USB data cable and tap **Use this pet** (**Done** on earlier firmware).
3. Send a prompt in a new local chat. When the pet reacts, tap it to see the chat title. You can close the setup windows. For wireless, choose **Go wireless** and keep USB connected until Bluetooth is confirmed.

Hooks start one companion when needed. It rests after sessions and explicit setup/settings holds end; it does not start merely at login. You can close the setup windows while your pet is working. Settings and firmware updates use Chrome Web Serial, including the identical updater bundled for offline use.

**Release status:** 0.3.1 is the current accepted release. Its build, package, browser and native Intel Mac checks passed. The physical Mac checklist passed for Claude Code by maker report on 2026-12-04; battery-fitted assembled-case recovery and both management-capable firmware slots also passed. The original preview assets were promoted without rebuilding, and the live setup/update feed was verified. Codex hardware testing is deferred to a future Windows companion and is outside this release's acceptance scope. See [acceptance and remaining work](docs/acceptance.md).

## How it fits together

Native Windows 11 x64 and Ubuntu Desktop 26.04 LTS x64 support is in testing. Each platform gets its own preview and acceptance checks for local Codex and Claude Code, USB and Bluetooth. See the [desktop qualification checklist](docs/acceptance.md#windows-and-ubuntu-candidates).

```text
Claude Code / Codex hooks
         ↓ normalized observations in a durable local inbox
Python companion → session model → USB or Bluetooth → S3 touchscreen
                              ↘ HTTP snapshot / SSE → browser habitat

Chrome Web setup → device settings and acknowledged A/B firmware updates
```

The companion yields device ownership during Web setup. The website does not control the local companion through a localhost bridge. Sessions, prompts, and tool output remain separate: displays receive bounded activity metadata rather than conversation content.

| Directory | Maintained component |
| --- | --- |
| `firmware/AgentPets_ES3C35P` | Arduino S3 display, touch, audio, power, transport, and A/B management |
| `host/agent_pets_habitat` | Companion, hooks, lifecycle, local browser host, installation and recovery |
| `site` | Setup website and Web Serial settings/updater source |
| `assets` | Current character/scenery/audio sources and reviewed Monke production inputs |
| `tools` | Firmware/release packaging and current artwork production |

## Browser habitat and development

The browser renderer works with the same model and host on Windows, macOS, and Linux. The installed Mac companion exposes **Connections → Open habitat**. Its on-demand restart/port behavior and artwork differences are documented in [architecture](docs/architecture.md#browser-habitat-boundary); automatic rediscovery and parity improvements are deferred.

For standalone browser development, use a persistent Python 3.10+ environment:

```sh
python -m pip install -e '.[dev,usb,bluetooth]'
python host/habitat.py serve --demo --open --port 0
```

The demo is isolated from live sessions. For real standalone activity, run `install-hooks both`, review the commands in your agents, then `serve --open`. `uninstall-hooks both` removes this integration. Standalone state defaults to `~/.agent-pets/habitat`; select another profile with global `--state-dir`. Installed Mac companion state is separate.

```sh
python -m pytest host/tests
node --test site/device/protocol.test.mjs site/release.test.mjs
```

Browser acceptance also requires Playwright/Chromium. Native lifecycle checks require macOS. See [contributor instructions](AGENTS.md), [hardware/build](docs/es3c35p.md), [activity protocol](docs/habitat-protocol.md), [artwork](docs/artwork.md), [release maintenance](docs/companion-release.md), and [maker recovery](docs/recovery.md).

## Origins and license

Agent Pets evolved from Marcio Granzotto Rodrigues's Clawd notification display. The original C6 firmware, SDL simulator, and macOS menu bar application are retired; their history remains in Git. The original Clawd SVG artwork remains part of the current project. [MIT license](LICENSE).
