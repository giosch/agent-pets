#!/usr/bin/env python3
"""Launch the local habitat, register agent hooks, or manage renderer packs."""
import argparse
from contextlib import contextmanager, nullcontext
import json
import os
from pathlib import Path
import sys
import threading
import webbrowser

from agent_pets_daemon.session_store import write_json_atomic
from agent_pets_habitat.adapters import SOURCES


@contextmanager
def state_owner(directory: Path):
    """One writer per state directory, even when starting on a different port."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "host.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError(f"A habitat already owns {directory}") from error
        yield


def run_demo(habitat, stop):
    from agent_pets_habitat.adapters import normalize
    events = [
        ("claude", "a", "PreToolUse", "Edit"), ("codex", "b", "PreToolUse", "Bash"),
        ("claude", "c", "PreToolUse", "Read"), ("codex", "d", "PreToolUse", "apply_patch"),
        ("codex", "d", "PermissionRequest", "apply_patch"), ("claude", "a", "Stop", ""),
        ("codex", "d", "PostToolUse", "apply_patch"), ("claude", "a", "UserPromptSubmit", ""),
    ]
    while not stop.is_set():
        for index, (source, session, event, tool) in enumerate(events):
            signal = normalize(source, {"hook_event_name": event, "session_id": session, "tool_name": tool})
            habitat.apply(signal)
            if stop.wait(0.4 if index < 3 else 3.2):
                return
        for session, source in zip("abcd", ("claude", "codex", "claude", "codex")):
            habitat.apply(normalize(source, {"hook_event_name": "SessionEnd", "session_id": session}))
        if stop.wait(2):
            return


def serve(args, directory):
    from agent_pets_habitat.model import Habitat
    from agent_pets_habitat.server import HabitatServer
    from agent_pets_habitat.themes import Themes

    with nullcontext() if args.demo else state_owner(directory):
        habitat = Habitat(None if args.demo else directory / "sessions.json")
        with HabitatServer(args.port, habitat, Themes(directory / "packs"), demo=args.demo, directory=directory) as server:
            info = directory / "connection.json"
            stop = threading.Event()
            if args.demo:
                threading.Thread(target=run_demo, args=(habitat, stop), daemon=True).start()
            else:
                from agent_pets_habitat.companion import Companion
                server.companion = Companion(habitat, directory)
                server.companion.start()
                server.drain()
                write_json_atomic(info, {"port": server.server_port, "key": server.key, "management": server.management,
                                         "inbox": True, "pid": os.getpid()})
            url = f"http://127.0.0.1:{server.server_port}/"
            print(f"{'Demo' if args.demo else 'Live'} habitat at {url}", flush=True)
            try:
                if args.open:
                    webbrowser.open(url)
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                stop.set()
                if not args.demo:
                    server.companion.close()
                    info.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path,
                        default=Path(os.environ.get("AGENT_PETS_HOME", Path.home() / ".agent-pets" / "habitat")))
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    launcher = commands.add_parser("launch", help="Open the installed desktop habitat")
    launcher.add_argument("--background", action="store_true")
    commands.add_parser("stop", help="Stop this user’s live host")
    commands.add_parser("unregister", help="Remove installed hooks and sign-in startup")
    setup = commands.add_parser("desktop-install", help="Install or update this bundled desktop release")
    setup.add_argument("--no-open", action="store_true")
    preflight = commands.add_parser("setup", help="Install and set up Agent Pets")
    mode=preflight.add_mutually_exclusive_group()
    mode.add_argument("--preflight", action="store_true",
                           help="Use the isolated, 15-minute Mac feasibility profile")
    mode.add_argument("--gift",action="store_true",help=argparse.SUPPRESS)
    preflight.add_argument("--no-open",action="store_true")
    preflight.add_argument("--sha256", help="Pinned wheel SHA-256 from the candidate's install command")
    update = commands.add_parser("update", help="Update the companion from the accepted release channel")
    update.add_argument("--check",action="store_true",help="Check for a newer release without installing it")
    probe = commands.add_parser("mac-preflight", help="Inspect or remove the managed-Mac feasibility candidate")
    probe.add_argument("action", choices=("status", "open", "arm", "stop", "remove"))
    commands.add_parser("mac-preflight-worker")
    companion_actions={"status":"Show companion status without starting it",
        "pause":"Pause Agent Pets and prevent automatic activation",
        "resume":"Resume Agent Pets after a pause", "retry":"Retry a failed companion activation",
        "settings":"Open Connections in Chrome", "rollback":"Restore the previous companion release",
        "uninstall":"Uninstall the companion and its agent hooks, keeping preferences"}
    for action,description in companion_actions.items():commands.add_parser(action,help=description)
    demand_worker=commands.add_parser("demand-worker")
    demand_worker.add_argument("--attempt",required=True,type=Path)
    commands.add_parser("rollback-desktop", help="Restore the previous installed release")
    uninstall = commands.add_parser("uninstall-desktop", help="Uninstall the desktop app")
    uninstall.add_argument("--purge-data", action="store_true", help="Also erase saved sessions and installed packs")
    uninstall.add_argument("--choose-data", action="store_true", help="Ask whether to keep saved habitat data")
    commands.add_parser("self-test", help="Verify the bundled runtime and artwork")
    web_setup = commands.add_parser("web-setup", help="Serve the bundled USB settings/updater page offline")
    web_setup.add_argument("--port", type=int, default=0)
    start = commands.add_parser("serve", help="Serve the browser habitat on loopback")
    start.add_argument("--port", type=int, default=19873)
    start.add_argument("--open", action="store_true", help="Open a local browser tab")
    start.add_argument("--demo", action="store_true", help="Play an isolated four-session scenario")
    display = commands.add_parser("serial-display", help="Drive the ES3C35P USB pet display")
    display.add_argument("--port", required=True, help="Serial port, for example COM5")
    display.add_argument("--url", help="Host URL for a demo or a host without discovery")
    wireless = commands.add_parser("bluetooth-display", help="Drive an OS-paired ES3C35P using HID with GATT fallback")
    wireless.add_argument("--address", help="Select a specific GATT fallback device address (UUID on macOS)")
    wireless.add_argument("--serial", help="Select a specific HID Agent Pets serial number")
    wireless.add_argument("--transport", choices=("auto", "hid", "gatt"), default="auto",
                          help="Prefer HID with GATT fallback, or force one transport")
    wireless.add_argument("--url", help="Host URL for a demo or a host without discovery")
    hook = commands.add_parser("hook", help="Read one runtime hook from standard input")
    hook.add_argument("source", choices=SOURCES)
    for command in ("install-hooks", "uninstall-hooks"):
        sub = commands.add_parser(command)
        sub.add_argument("source", choices=(*SOURCES, "both"), default="both", nargs="?")
    export = commands.add_parser("export-pack", help="Export a self-contained SVG renderer pack")
    export.add_argument("kind", choices=["character", "habitat"])
    export.add_argument("id")
    export.add_argument("destination", type=Path)
    install = commands.add_parser("install-pack", help="Install a pack for the browser renderer")
    install.add_argument("archive", type=Path)
    argv=sys.argv[1:]
    command_index=0
    while command_index<len(argv):
        if argv[command_index]=="--state-dir":command_index+=2
        elif argv[command_index].startswith("--state-dir="):command_index+=1
        else:break
    # Existing installation instructions remain valid without advertising the old namespace.
    if command_index<len(argv) and argv[command_index]=="gift":
        if command_index+1==len(argv):parser.error("Specify a companion command, such as status or settings")
        argv=argv[:command_index]+argv[command_index+1:]
        if argv[command_index] not in companion_actions and argv[command_index] not in {"-h","--help"}:
            parser.error("Unknown companion command")
    args = parser.parse_args(argv)
    directory = args.state_dir.expanduser().resolve()
    if args.command=="update":
        from agent_pets_habitat.companion_update import run as update_companion
        update_companion(check_only=args.check)
    elif args.command=="demand-worker":
        from agent_pets_habitat.demand_worker import worker
        worker(directory,args.attempt)
    elif args.command in companion_actions:
        from agent_pets_habitat.gift_install import command
        command(args.command)
    elif args.command=="setup" and not args.preflight:
        from agent_pets_habitat.gift_install import setup as setup_gift
        setup_gift(args.sha256,no_open=args.no_open)
    elif args.command in {"setup", "mac-preflight", "mac-preflight-worker"}:
        from agent_pets_habitat import mac_preflight
        if args.command == "setup":
            mac_preflight.setup(args.sha256)
        elif args.command == "mac-preflight-worker":
            mac_preflight.worker(directory)
        else:
            mac_preflight.command(args.action)
    elif args.command == "web-setup":
        from agent_pets_habitat.web_setup import serve as serve_web_setup
        serve_web_setup(args.port)
    elif args.command == "bluetooth-display":
        from agent_pets_habitat.device_display import run
        run(directory, args.url, args.address, args.transport, args.serial)
    elif args.command == "serial-display":
        from agent_pets_habitat.serial_display import run
        run(args.port, directory, args.url)
    elif args.command == "desktop-install":
        from agent_pets_habitat.installation import activate, installer_payload
        if not getattr(sys, "frozen", False):
            parser.error("Run the downloaded desktop installer")
        activate(installer_payload(sys.executable), directory, not args.no_open)
    elif args.command == "rollback-desktop":
        from agent_pets_habitat.installation import rollback
        rollback(directory)
    elif args.command == "uninstall-desktop":
        from agent_pets_habitat.installation import uninstall
        purge = args.purge_data
        if args.choose_data and os.name == "nt":
            import ctypes
            choice = ctypes.windll.user32.MessageBoxW(None, "Keep saved sessions, preferences and artwork for a future install?\n\nYes keeps your data. No erases it. Cancel keeps Agent Pets installed.",
                                                       "Uninstall Agent Pets Habitat", 0x23)
            if choice == 2:
                return
            purge = choice == 7
        uninstall(directory, purge)
    elif args.command == "self-test":
        import sqlite3
        from agent_pets_habitat.themes import Themes
        from agent_pets_habitat.server import WEB
        with sqlite3.connect(":memory:") as db:
            db.execute("SELECT 1")
        if ("character", "clawd") not in Themes(directory / "packs").packs or not (WEB / "connections.js").is_file():
            raise RuntimeError("Missing desktop resources")
        from agent_pets_habitat.web_setup import ASSETS, verify_bundle
        if ASSETS.is_dir():
            verify_bundle()
        from agent_pets_habitat.companion import FIRMWARE, firmware_payload
        if FIRMWARE.is_dir():
            firmware_payload()
            import serial
            import bleak
            from agent_pets_habitat.hid_display import load_hid
            load_hid()
            if sys.platform == "darwin":
                # Importing the native backend checks its bundled dependencies;
                # it does not create a Bluetooth manager or request permission.
                import bleak.backends.corebluetooth.client
                import bleak.backends.corebluetooth.scanner
    elif args.command in {None, "launch"}:
        from agent_pets_habitat.desktop import launch
        launch(directory, getattr(args, "background", False))
    elif args.command == "stop":
        from agent_pets_habitat.desktop import control
        control(directory, "stop")
    elif args.command == "unregister":
        from agent_pets_habitat.desktop import control, login
        from agent_pets_habitat.hooks import configure
        for source in SOURCES:
            configure(source, directory, remove=True)
        login(directory, False)
        control(directory, "stop")
    elif args.command == "serve":
        serve(args, directory)
    elif args.command == "hook":
        from agent_pets_habitat.hooks import forward
        forward(args.source, directory, sys.stdin.buffer)
        if args.source == "codex":
            print("{}")
    elif args.command in {"install-hooks", "uninstall-hooks"}:
        from agent_pets_habitat.hooks import configure
        for source in SOURCES if args.source == "both" else (args.source,):
            print(configure(source, directory, remove=args.command == "uninstall-hooks"))
    elif args.command == "export-pack":
        from agent_pets_habitat.themes import Themes
        pack = Themes(directory / "packs").packs.get((args.kind, args.id))
        if not pack:
            parser.error(f"Unknown {args.kind} pack {args.id}")
        pack.archive(args.destination)
        print(args.destination)
    else:
        from agent_pets_habitat.themes import install_pack
        print(install_pack(args.archive, directory / "packs"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        print(f"Habitat: {error}", file=sys.stderr)
        sys.exit(1)
