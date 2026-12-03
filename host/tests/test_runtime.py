"""Integrity boundaries of the installed companion runtime."""
import json
from types import SimpleNamespace
import pytest
from agent_pets_habitat import runtime as pre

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
    monkeypatch.setattr(pre, "default_install_root", lambda: tmp_path)
    with pytest.raises(RuntimeError, match="sha256"):
        pre.own_wheel()
    assert pre.own_wheel("b" * 64)[2] == "b" * 64
