"""Feasibility gate isolation and failure boundaries, without native hardware."""
from contextlib import contextmanager
import http.client
import io
import json
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

import pytest

from agent_pets_habitat import mac_preflight as pre
from agent_pets_habitat import hooks


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    state = tmp_path / "probe state"
    state.mkdir()
    lock = threading.RLock()

    @contextmanager
    def gate(directory):
        with lock:
            yield

    monkeypatch.setattr(pre, "gate", gate)
    monkeypatch.setattr(pre.time, "time", lambda: 1000.)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    pre.atomic(state / "mac-preflight.json", {
        "marker": pre.MARKER, "enabled": True, "expires": 1900.,
        "generation": "one", "started_at": 900., "starts": [], "version": "0.2.0a1"})
    return state


def test_job_has_no_login_or_automatic_failure_restart(tmp_path):
    config = pre.job(tmp_path / "profile", tmp_path / "runtime/agent-pets")
    assert config["Label"] == pre.LABEL
    assert not {"RunAtLoad", "KeepAlive", "QueueDirectories", "StartInterval"} & config.keys()
    assert config["ProgramArguments"][-1] == "mac-preflight-worker"
    assert "LaunchAgents" not in str(pre.install_root())
    assert "AgentPetsDesktop" not in str(pre.install_root())


@pytest.mark.parametrize("enabled,expires", [(False, 1900), (True, 999)])
def test_inactive_hooks_do_not_create_activity_database(isolated, monkeypatch, enabled, expires):
    config = pre.read(isolated / "mac-preflight.json")
    config.update(enabled=enabled, expires=expires)
    pre.atomic(isolated / "mac-preflight.json", config)
    from agent_pets_habitat import presence
    monkeypatch.setattr(presence, "claude_owner", lambda: (0, ""))
    monkeypatch.setattr(pre, "wake", lambda *_: pytest.fail("inactive hook attempted wake"))
    hooks.forward("claude", isolated, io.StringIO(json.dumps({
        "hook_event_name": "UserPromptSubmit", "session_id": "one"})))
    assert not (isolated / "activity.sqlite3").exists()


def test_enqueue_precedes_wake_and_is_durable(isolated, monkeypatch):
    calls = []
    monkeypatch.setattr(pre, "wake", lambda directory: calls.append((directory / "activity.sqlite3").exists()))
    from agent_pets_habitat.adapters import Signal
    assert pre.enqueue_signal(isolated, Signal("codex", "one", "prompt"))
    assert calls == [True]


def test_native_wake_never_waits_for_hardware_or_registration(isolated, monkeypatch):
    calls = []
    monkeypatch.setattr(pre.os, "getuid", lambda: 501, raising=False)
    monkeypatch.setattr(pre.subprocess, "Popen", lambda args, **kw: calls.append((args, kw)))
    monkeypatch.setattr(pre, "register", lambda *_: pytest.fail("hook waited on registration"))
    assert pre.wake(isolated)
    assert calls[0][0] == ["/bin/launchctl", "kickstart", "gui/501/" + pre.LABEL]
    assert "-k" not in calls[0][0]
    assert calls[0][1]["start_new_session"] is True


def test_failure_budget_blocks_hook_spam(isolated, monkeypatch):
    config = pre.read(isolated / "mac-preflight.json")
    config["starts"] = [990., 991., 992.]
    pre.atomic(isolated / "mac-preflight.json", config)
    monkeypatch.setattr(pre.subprocess, "Popen", lambda *_a, **_kw: pytest.fail("restart storm"))
    assert pre.wake(isolated) is False


@pytest.mark.parametrize("source", ["claude", "codex"])
def test_configure_and_remove_preserve_other_profiles_and_unknown_groups(isolated, source):
    path = hooks.config_path(source)
    path.parent.mkdir(parents=True)
    other = hooks.expected_handler(source, isolated.parent / "production")
    unknown = {"matcher": "custom", "hooks": [], "future": {"x": 1}}
    baseline = {"unrelated": True, "hooks": {"SessionStart": [
        {"hooks": [other, {"type": "command", "command": "some-other-tool"}]}, unknown]}}
    path.write_text("\ufeff" + json.dumps(baseline), encoding="utf-8")
    hooks.configure(source, isolated)
    configured = json.loads(path.read_text(encoding="utf-8"))
    assert configured["hooks"]["SessionStart"][:2] == baseline["hooks"]["SessionStart"]
    pre.remove_hooks(isolated)
    assert json.loads(path.read_text(encoding="utf-8")) == baseline


def test_own_wheel_requires_hash_and_rejects_embedded_credentials(monkeypatch):
    direct = {"url": "https://github.com/x/a.whl", "archive_info": {"hashes": {"sha256": "a" * 64}}}
    dist = SimpleNamespace(version="0.2.0a1", read_text=lambda _: json.dumps(direct))
    monkeypatch.setattr(pre.importlib.metadata, "distribution", lambda _: dist)
    version, url, digest = pre.own_wheel()
    assert version == "0.2.0a1" and digest == "a" * 64 and url.endswith("#sha256=" + digest)
    direct["url"] = "https://secret:password@example.com/a.whl"
    with pytest.raises(RuntimeError, match="wheel URL"):
        pre.own_wheel()


def test_provision_refuses_unrecognized_directory(tmp_path, monkeypatch):
    root = tmp_path / "unrelated"
    root.mkdir()
    important = root / "keep.txt"
    important.write_text("keep")
    monkeypatch.setattr(pre, "own_wheel", lambda *_: ("0.2.0a1", "https://example.com/a.whl", "a" * 64))
    with pytest.raises(RuntimeError, match="unrecognized"):
        pre.provision(root, "uv")
    assert important.read_text() == "keep"


def test_uv_empty_archive_info_requires_explicit_published_pin(monkeypatch, tmp_path):
    dist = SimpleNamespace(version="0.2.0a1", read_text=lambda _: json.dumps({
        "url": "https://github.com/x/a.whl", "archive_info": {}}))
    monkeypatch.setattr(pre.importlib.metadata, "distribution", lambda _: dist)
    monkeypatch.setattr(pre, "install_root", lambda: tmp_path)
    with pytest.raises(RuntimeError, match="sha256"):
        pre.own_wheel()
    assert pre.own_wheel("b" * 64)[2] == "b" * 64


def test_diagnostics_store_acknowledgements_without_payloads(isolated):
    pre.record_ack(isolated, "USB")
    pre.record_ack(isolated, "HID")
    pre.record_events(isolated, {"claude": {"time": 999., "kind": "tool", "prompt": "secret"}})
    assert set(pre.read(isolated / "transport-evidence.json")["transports"]) == {"USB", "HID"}
    assert pre.read(isolated / "agent-evidence.json")["events"] == {"claude": {"time": 999., "kind": "tool"}}


def test_evidence_from_previous_generation_is_not_reused(isolated):
    pre.record_ack(isolated, "HID")
    config = pre.read(isolated / "mac-preflight.json")
    config.update(generation="two", started_at=1000.)
    pre.atomic(isolated / "mac-preflight.json", config)
    pre.record_ack(isolated, "USB")
    pre.record_events(isolated, {"claude": {"time": 999., "kind": "tool"}})
    assert set(pre.read(isolated / "transport-evidence.json")["transports"]) == {"USB"}
    assert pre.read(isolated / "agent-evidence.json")["events"] == {}


def test_denied_registration_keeps_test_disabled(isolated, monkeypatch):
    config = pre.read(isolated / "mac-preflight.json")
    config["enabled"] = False
    pre.atomic(isolated / "mac-preflight.json", config)
    def deny(_):
        raise RuntimeError("Policy denied registration")
    monkeypatch.setattr(pre, "register", deny)
    with pytest.raises(RuntimeError, match="Policy"):
        pre.enable_registered(isolated, config)
    assert not pre.read(isolated / "mac-preflight.json")["enabled"]
    assert "denied" in pre.read(isolated / "activation-error.json")["message"]


def test_stop_during_registration_cannot_be_undone(isolated, monkeypatch):
    config = pre.read(isolated / "mac-preflight.json")
    config.update(enabled=False, registering=True)
    pre.atomic(isolated / "mac-preflight.json", config)
    def concurrent_stop(_):
        stopped = pre.read(isolated / "mac-preflight.json")
        stopped.update(enabled=False, registering=False)
        pre.atomic(isolated / "mac-preflight.json", stopped)
    monkeypatch.setattr(pre, "register", concurrent_stop)
    with pytest.raises(RuntimeError, match="test changed"):
        pre.enable_registered(isolated, config)
    assert not pre.read(isolated / "mac-preflight.json")["enabled"]


def test_launchd_evidence_requires_the_actual_pid(isolated, monkeypatch):
    monkeypatch.setattr(pre.os, "getuid", lambda: 501, raising=False)
    config = {"launcher": "/Users/friend/probe/agent-pets"}
    result = SimpleNamespace(returncode=0, stdout=config["launcher"] + "\n  pid = 123\n")
    monkeypatch.setattr(pre.subprocess, "run", lambda *_a, **_kw: result)
    assert pre.launchd_matches(config, 123)
    assert not pre.launchd_matches(config, 12)


@pytest.mark.parametrize("action,extra", [
    ("login", {"enabled": True}), ("uninstall", {"purge": True}),
    ("device-update", {}), ("updates", {}), ("finish", {})])
def test_preflight_http_cannot_change_real_install_or_firmware(isolated, action, extra):
    from agent_pets_habitat.model import Habitat
    from agent_pets_habitat.server import HabitatServer
    from agent_pets_habitat.themes import Themes
    host = HabitatServer(0, Habitat(), Themes(isolated / "packs"), directory=isolated)
    host.companion = SimpleNamespace(request=lambda *_: pytest.fail("device action escaped preflight gate"),
                                     poll_native=lambda: None)
    thread = threading.Thread(target=host.serve_forever, daemon=True)
    thread.start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", host.server_port, timeout=2)
        connection.request("POST", "/manage", json.dumps({"action": action, **extra}),
                           {"Content-Type": "application/json", "Authorization": "Bearer " + host.management})
        response = connection.getresponse()
        assert response.status == 400
        assert "disabled" in json.loads(response.read())["error"]
        connection.close()
    finally:
        host.shutdown()
        host.server_close()
        thread.join(2)
