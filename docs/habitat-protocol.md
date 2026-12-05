# Pet habitat activity protocol v1

A display consumes session facts and chooses its own poses, colors, and layout. The companion implements HTTP snapshots and Server-Sent Events over loopback TCP; device transports bind the same activity model.

## Connect a display

Start the host with `python host/habitat.py serve`. Open `GET /v1/events` on the printed address (normally `http://127.0.0.1:19873`). The response is UTF-8 `text/event-stream`. Each unnamed SSE event has one JSON object in its `data` field. A colon-prefixed heartbeat keeps an idle connection open. A polling display can use `GET /v1/snapshot` for current state.

Every new connection receives a complete snapshot first. Replace the local collection with it even if the host’s sequence is lower than a previous connection. Process subsequent updates in sequence order. A slow consumer can receive a fresh snapshot when it falls behind. A reconnect restores persistent attention and activity. Brief events belong only to the live connection on which they arrive.

```json
{"version":1,"type":"snapshot","sequence":12,"sessions":[{"id":"codex:abc","order":2,"activity":"editing","attention":"none","helpers":0}]}
{"version":1,"type":"update","sequence":13,"session":{"id":"codex:abc","order":2,"activity":"idle","attention":"ready","helpers":0},"moment":"completed"}
{"version":1,"type":"remove","sequence":14,"id":"codex:abc"}
```

## Messages and session fields

| Field | Meaning |
|---|---|
| `version` | Integer protocol major version. Implementations using v1 can ignore additional fields. |
| `sequence` | Host revision. It increases for each committed change and is persisted. Duplicate or older deltas within a connection can be ignored. |
| `id` | Opaque stable session identity. The current host namespaces local IDs by runtime. Treat the whole value as a key. |
| `order` | Nonnegative, stable order of appearance. Use it for tie-breaking and deriving a session’s palette while it is open. |
| `activity` | `idle`, `working`, `inspecting`, `editing`, `executing`, `building`, `transferring`, `researching`, `coordinating`, or `external`. A limited endpoint can draw a single working pose for all active categories. |
| `attention` | `none`, `question`, `approval`, `failure`, or `ready`. A normal finished turn remains ready until the chat continues or ends. |
| `helpers` | Number of known active helpers associated with the parent session. |
| `active_calls` | Number of observed tool calls still running in this session. Older hosts can omit this field. |
| `activity_since` | Optional Unix timestamp for the beginning of the observed activity/attention state. Unknown historical start times remain absent. |
| `progress_done`, `progress_total`, `progress_kind` | Optional actual completed/total counts reported by a successful native plan/task-list tool, with kind `steps` or `tasks`. These are not inferred work estimates. |
| `moment` | Optional on an update. Play `forked`, `completed`, `setback`, `compacted`, or `interrupted` once, then return to the current pose. An outstanding blocking alert has priority. |

A session start explicitly marked `source: "fork"` produces a split reaction for that child once. Snapshots carry no moments.

An update replaces the entire record for its session and a remove deletes that ID. An empty snapshot represents an available host with no open sessions. A disconnected transport represents loss of contact. The browser shows those conditions separately. Endpoints can choose their own capacity. Rank question/approval/failure first, ready second, and ordinary activity third, then use increasing `order`.

The host retains normalized identifiers needed to correlate tool requests, turns, and helpers. Raw prompts, diffs, paths, and tool results are excluded from the display stream. Register hooks once for each local runtime. Current hooks write normalized observations into a per-user SQLite inbox, then notify the host through an authenticated loopback request. The host drains the inbox before publishing its connection information on startup. A session that closed during downtime therefore disappears from the restored snapshot.

## Renderer packs

Built-in authoring manifests live under `assets/habitat/packs`. A character supplies an `idle` SVG and optional pose artwork. A habitat supplies a `scene` SVG. Use the `colors` map for character source colors named `body`, `shadow`, and `accent`. The browser exporter substitutes the session palette and sets `data-pose` on the SVG root, so a single SVG can express several poses. Characters can fall back to their idle drawing for unsupported poses.

```sh
python host/habitat.py export-pack character fox fox.zip
python host/habitat.py export-pack habitat grove grove.zip
python host/habitat.py install-pack fox.zip
```

The SVG renderer’s archive contains a format-1 `manifest.json` and its referenced SVG files. Install writes a validated copy in the local habitat’s `packs` directory. Restart the host to load it. Characters and habitats with separate IDs can be mixed freely. A new hardware renderer can use its own format and exporter. Its activity messages stay the same.

Pixel-art characters can instead provide an optional `fur_palettes` list (1–32
palettes). Each palette has exactly `fur.shadow`, `fur.base`, and `fur.highlight`
hex colors. Set `colors` to `{}` when using this mode. SVG elements tagged with
`data-material="fur.base"` (or either of the other fur roles) receive that role's
fill; all other elements retain their source colors, even if their RGB values
match fur. The session variant selects a palette modulo the list length. This
optional format-1 extension leaves legacy `colors` packs unchanged. See the
[Monke pilot pipeline](../tools/monke/README.md) for authoring and previews.

## Physical transport binding

The S3 USB/HID/GATT adapters bound and encode complete scene snapshots, heartbeat and one-shot reaction updates. USB uses newline-delimited records (4096-byte command bound). Bluetooth uses acknowledged framed records with fragmentation/reassembly; the host retains the current snapshot and resynchronizes after reconnect or a rejected heartbeat. Device transport definitions are in `serial_display.py`, `bluetooth_display.py`, `hid_display.py` and the S3 `bluetooth_link` implementation.

A full snapshot is sent on connection, recovery and scene changes. Between changes the companion sends `{"hb":"ACTIVITY_TOKEN","t":43200}` every two seconds; `t` is local seconds since midnight. A matching token on the same live transport renews the scene and synchronizes its clock without resetting screen idle. A gap, transport change or token mismatch requires a fresh snapshot. Records use the existing transport acknowledgements. If the first heartbeat is rejected, the companion falls back to full snapshots every two seconds; rejection after compact updates were established first resynchronizes the scene and then probes heartbeat support again. When the backend is unavailable, the companion sends version-1 `bridge_status` with `backend: false` instead of a scene. Companion freshness expires after 3.5 seconds and scene freshness after five seconds.

The paired-device snapshot includes an optional `activity_token` (up to 64 bytes), derived from the backend revision and all session state, including pets outside the three visible slots. Elapsed-time refreshes and acknowledged one-shot reactions do not change it. Reconnecting to the same scene reconstructs the same token, preserving the idle timer; real session updates and removals advance it. The token is independent of per-record transport transaction IDs.

Management is a separate capability-negotiated role. `device_info` identifies board, unit, firmware/build and capabilities; Web setup prevents scene writes until Done. The firmware updater uses correlated `fw_begin`, `fw_chunk`, `fw_finish` and abort/verification operations. See `site/device/protocol.mjs` and its negative/ACK tests, and [ownership architecture](architecture.md#device-ownership-and-updating).

On a capability-enabled device, the companion sends version-1 `intentional_rest` and waits for the transport acknowledgement before closing on an intentional exit. Only the current fresh bridge may request rest; heartbeats cannot resume it, and only a validated complete snapshot clears it. Unannounced bridge expiry remains an interruption. The maker USB `connection_status` query reports current status, actual USB/Bluetooth presence, bridge freshness, intentional rest and whether the offline pose is selected, without renewing activity or screen idle.

## Native Codex execution evidence

On Windows, the companion can resolve a Codex shell permission before PostToolUse when a unique direct child shell of the same native agent is already executing the exact command. It compares a local SHA-256 fingerprint, the parent PID plus creation identity, and the child creation time against the tool observation. Only that call's approval clears; its executing state and other pending waits remain. Duplicate commands, missing evidence, unsupported platforms and unrelated tools keep their permission state until a normal hook resolves it. Commands are fingerprinted in memory and are not retained or sent to displays. The exact native UTF-8 shell setup prefix is normalized before hashing.
