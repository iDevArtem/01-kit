import socket
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from local_mongo import HOST, free_port, local_uri
from zeroone_delivery.core.config import Settings


def test_kit_format_is_stable_from_both_working_directories():
    root = Path(__file__).resolve().parents[2]
    for cwd, cli in [(root, "kit"), (root / "backend", "../kit")]:
        subprocess.run(
            [sys.executable, "-m", "ruff", "format", "--no-cache", "--check", cli],
            cwd=cwd,
            check=True,
        )


def test_port_probe_rejects_listeners_but_allows_immediate_restart():
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind((HOST, 0))
        port = listener.getsockname()[1]
        listener.listen()
        with pytest.raises(OSError):
            free_port(port)
        # Make the server close first. Its connection can remain in TIME_WAIT.
        with socket.create_connection((HOST, port), timeout=2) as client:
            connection, _ = listener.accept()
            connection.close()
            assert client.recv(1) == b""
    assert free_port(port) == port


def test_development_cannot_target_a_remote_database_or_origin():
    config = {
        "origin": "http://127.0.0.1:3260",
        "database": "kit_development",
        "mongo_uri": local_uri(27601),
        "session_secret": "x" * 48,
    }
    for override in (
        {"mongo_uri": local_uri(27601).replace(HOST, "remote.invalid")},
        {"database": "production"},
        {"origin": "https://remote.invalid"},
    ):
        with pytest.raises(ValidationError):
            Settings(**(config | override))


def test_core_local_configuration_needs_no_account_files(tmp_path, monkeypatch, reference_profiles):
    import dev

    monkeypatch.setenv("KIT_PROFILE", "core")
    monkeypatch.setitem(dev.PRODUCT, "web", True)
    with pytest.raises(ValueError, match="Web requires identity"):
        dev.settings()
    monkeypatch.setitem(dev.PRODUCT, "web", False)
    monkeypatch.setattr(dev, "SECRET", tmp_path / "missing.key")
    monkeypatch.setattr(dev, "FACTOR_KEYS", tmp_path / "missing.keys")
    cfg = dev.settings()
    assert cfg.session_secret is None and cfg.factor_keys == ()


@pytest.mark.asyncio
async def test_core_can_gain_identity_without_replacing_lost_keys(db, tmp_path, monkeypatch):
    import dev
    from migrations.runner import migrate

    await migrate(db)
    monkeypatch.setattr(dev, "SECRET", tmp_path / "session.key")
    monkeypatch.setattr(dev, "FACTOR_KEYS", tmp_path / "totp.keys")
    await dev.ensure_account_keys(db)
    original = dev.SECRET.read_bytes()
    assert len(original) >= 43 and dev.FACTOR_KEYS.is_file()
    assert dev.SECRET.stat().st_mode & 0o077 == 0
    await dev.ensure_account_keys(db)
    assert dev.SECRET.read_bytes() == original
    monkeypatch.setattr(dev, "SECRET", tmp_path / "missing")
    with pytest.raises(SystemExit, match="original"):
        await dev.ensure_account_keys(db)
    monkeypatch.setattr(dev, "FACTOR_KEYS", tmp_path / "missing-factors")
    await db.users.insert_one({"_id": "existing"})
    with pytest.raises(SystemExit, match="original"):
        await dev.ensure_account_keys(db)
    assert not dev.SECRET.exists() and not dev.FACTOR_KEYS.exists()
