# Architecture

## Components and data flow

Local Claude Code and Codex command hooks normalize observed activity into a durable per-profile SQLite inbox. The Python companion drains it through one state writer, reconciles process evidence, and publishes versioned session snapshots and live events. The S3 renderer and browser choose their poses from the same activity vocabulary. Prompts, commands, diffs, and tool results are not display content. Session titles come from local agent metadata.

The model tracks stable session identity/palette order, active tools/helpers, attention, observed activity age and genuine reported progress counts. Attention gets priority among three visible pets; overflow represents other sessions. Reconnect starts from a complete snapshot, without replaying transient reactions.

## On-demand Mac lifecycle

The installed companion targets Apple silicon, macOS 15+, existing uv and Python 3.14. Hooks durably enqueue before requesting activation. The first demand each GUI login registers a launchd job stored outside automatic LaunchAgents discovery. QueueDirectories demand starts the worker; there is no RunAtLoad, unconditional KeepAlive, login-started worker, or permanent watchdog.

Producer/exit and activation gates, a singleton writer lock, generation-scoped markers and replay checkpoints protect concurrent first hooks, shutdown, pause, upgrades, and rollback. Any hook reconciles all sessions but refreshes only its own evidence. Exact dedicated owner identity can pin a quiet session. Shared IDE process existence does not prove a particular chat remains open.

Unverified sessions park after five awake minutes ready or sixty awake minutes working/waiting. Parking preserves state for the next own event. Sleep, browser polls and unrelated hooks do not consume or reset these budgets. Previous-login state is parked before publication. After the final session/explicit hold ends, a sixty-second grace and final locked check precede intentional rest and handle teardown. Missing hardware does not extend lifetime. Setup and explicit settings have fifteen-minute holds. First enrollment records the unit without ending the setup hold. A fresh UserPromptSubmit from an installed integration and a subsequent acknowledged USB scene containing that session complete first use. Opening a browser tab never extends the deadline.

Three unhealthy starts in five minutes stop retries; starts are throttled by ten seconds, with a twenty-second local startup deadline. Failed demand retains events. Retry or fresh demand after cooldown recovers. Pause prevents relaunch, and uninstall gates delayed hooks. Staged versioned environments are self-tested before an atomic runtime switch; journals compensate interrupted changes and preserve hook groups belonging to others.

Current installed paths remain `~/.agent-pets/gift` and `~/Library/Application Support/AgentPetsGift`; launchd label is `io.agentpets.gift`. Historical strings in ownership markers and journal fields are intentional installed contracts. Source modules use neutral names: installer, runtime, install_transaction, storage and control.

## Device ownership and updating

The companion owns the normal live USB/Bluetooth connection, prefers USB, and uses native vendor-defined HID with custom GATT fallback for wireless. Wireless enrollment requires explicit consent; the chosen unit cannot be silently replaced. Main-thread native discovery/teardown is required on macOS.

First welcome enters Web setup. A recipient can tap Use this pet to keep the current preferences and resume live USB. Earlier firmware labels this action Done. For settings and firmware, use Settings → Web setup on the pet, Connect on the website, then Return to habitat. A distinct management USB product string keeps the same VID/PID/unit identity. The companion excludes it before opening; firmware rejects live USB/Bluetooth scene writes throughout management. Done restores normal identity and a full live snapshot. Management survives update verification, with a safe on-device exit for an abandoned tab. Intentional rest is distinct from unexpected disconnect.

The website's acknowledged A/B updater validates complete image, board, layout, size and digest before sending. It confirms the same unit and expected build after reboot. Versioned browser code, metadata and firmware are cached together and bundled identically in Python for offline Web setup. The public website has no localhost control bridge. ROM/erase-first flashing belongs only to maker provisioning/recovery.

The existing offline pose covers both intentional companion rest and interrupted activity. The habitat retains its compact connection symbol with hidden controls; tap it for details. Acknowledged intentional rest says **Ready for your next chat**, whereas an unexpected loss after companion contact says **Connection interrupted**. A fresh complete scene resumes live activity. Connection details show USB data-bus presence and an authenticated Bluetooth connection independently of companion freshness; a remembered pairing alone does not count as a link. Rest survives transport disconnection without suggesting a repair is needed, while the compact symbol still reflects whether a computer link exists.

## Browser habitat boundary

The demand worker serves the browser and the current model together. Connections → Open habitat opens its root renderer. An open browser tab does not extend worker lifetime. Each worker starts on an ephemeral port; an older tab retries its old address and offers the installed command to reopen Connections after sustained loss of contact. Browser appearance is origin-local, so preferences are also separate for a new port.

Foreground `serve` is a distinct persistent development mode, starts a hardware companion, and defaults to `~/.agent-pets/habitat`. It has no Mac demand lifetime policy. Its commands, installed packs and profile do not automatically target the installed Mac companion. Use an explicit profile for standalone workflows. The renderer's built-ins include Clawd and Patch Fox; Monke is added explicitly by device export and can be installed as a browser pack.

Existing foreground browser acceptance navigates explicitly to the new URL after restart. The website browser check uses a fixture server. Neither proves native demand-worker browser recovery. Launcher integration, automatic port rediscovery, appearance continuity and built-in artwork parity are deferred work, not claimed features of this cleanup.

## Platform and client coverage

The installed companion has candidate backends for native Windows 11 x64 and Ubuntu Desktop 26.04 LTS x64. Both share the Mac worker, SQLite inbox, parking rules and maintenance journal. Windows uses a per-user, triggerless Task Scheduler task running with the interactive token. A wake arriving during exit can queue a successor. Ubuntu arms a systemd user path unit on the first demand of the graphical login. Both the path and service stop with the graphical session.

The runner supervises the active worker and its startup deadline, and exits at rest. Windows uses the interactive session logon time and unbiased interrupt time. Ubuntu uses the logind display session, boot ID and monotonic clock. The versioned runtime lives under `%LOCALAPPDATA%/AgentPetsGift` or `$XDG_DATA_HOME/AgentPetsGift` (default `~/.local/share/AgentPetsGift`). The installed profile is `~/.agent-pets/gift` on all three platforms. WSL2 forwarding is deferred.

Both agents' local CLI and desktop/editor clients are in scope. See the [acceptance checklist](acceptance.md) for physical coverage. The standalone foreground renderer and hooks remain available separately.
