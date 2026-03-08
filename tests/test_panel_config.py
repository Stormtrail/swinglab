"""Tests for dashboard layout persistence (binary round-trip, version check, delete)."""

import struct

import pytest
from PySide6.QtCore import QByteArray

from wbb_golf.ui.panel_config import (
    save_dashboard_layout,
    load_dashboard_layout,
    delete_dashboard_layout,
    LAYOUT_VERSION,
)


@pytest.fixture(autouse=True)
def _redirect_config(tmp_path, monkeypatch):
    """Redirect CONFIG_DIR/CONFIG_FILE to tmp_path for isolation."""
    cfg_dir = tmp_path / "shanktuary"
    cfg_file = cfg_dir / "dashboard_layout.dat"
    monkeypatch.setattr("wbb_golf.ui.panel_config.CONFIG_DIR", cfg_dir)
    monkeypatch.setattr("wbb_golf.ui.panel_config.CONFIG_FILE", cfg_file)
    yield cfg_file


class TestRoundTrip:
    def test_save_then_load(self, _redirect_config):
        state = QByteArray(b"\x01\x02\x03payload")
        save_dashboard_layout(state)
        loaded = load_dashboard_layout()
        assert loaded is not None
        assert bytes(loaded) == b"\x01\x02\x03payload"

    def test_empty_state(self, _redirect_config):
        state = QByteArray(b"")
        save_dashboard_layout(state)
        loaded = load_dashboard_layout()
        assert loaded is not None
        assert bytes(loaded) == b""


class TestLoadReturnsNone:
    def test_no_file(self):
        assert load_dashboard_layout() is None

    def test_wrong_version(self, _redirect_config):
        cfg_file = _redirect_config
        cfg_file.parent.mkdir(parents=True, exist_ok=True)
        bad_version = struct.pack("<I", LAYOUT_VERSION + 99) + b"data"
        cfg_file.write_bytes(bad_version)
        assert load_dashboard_layout() is None

    def test_truncated_file(self, _redirect_config):
        cfg_file = _redirect_config
        cfg_file.parent.mkdir(parents=True, exist_ok=True)
        cfg_file.write_bytes(b"\x01\x00")  # Less than 4 bytes
        assert load_dashboard_layout() is None


class TestDelete:
    def test_delete_removes_file(self, _redirect_config):
        cfg_file = _redirect_config
        save_dashboard_layout(QByteArray(b"data"))
        assert cfg_file.exists()
        delete_dashboard_layout()
        assert not cfg_file.exists()

    def test_delete_no_file_is_noop(self):
        # Should not raise
        delete_dashboard_layout()
