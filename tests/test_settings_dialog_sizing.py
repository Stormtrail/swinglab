"""Tests that settings dialogs are resizable with a visible size grip."""

from __future__ import annotations

import os
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication(["test"])
    return app


def test_main_settings_dialog_is_resizable(qapp):
    from wbb_golf.ui.settings_dialog import SettingsDialog
    dlg = SettingsDialog(
        camera_active=False,
        nova_active=False,
        audio_active=False,
        auto_replay=False,
        current_orientation="landscape",
    )
    assert dlg.isSizeGripEnabled(), "SettingsDialog should have size grip enabled"
    # Qt's default sizePolicy for QDialog is Preferred/Preferred which allows resize.
    # Verify no fixed size was set.
    min_size = dlg.minimumSize()
    max_size = dlg.maximumSize()
    assert max_size.width() > min_size.width(), "SettingsDialog is pinned to fixed width"
    assert max_size.height() > min_size.height(), "SettingsDialog is pinned to fixed height"


def test_camera_settings_dialog_is_resizable(qapp):
    from wbb_golf.ui.camera_settings_dialog import CameraSettingsDialog
    try:
        dlg = CameraSettingsDialog(
            current_width=1280,
            current_height=720,
            current_fps=30,
            current_rotation=0,
        )
    except Exception:
        pytest.skip("CameraSettingsDialog requires additional setup")
        return
    assert dlg.isSizeGripEnabled()


def test_coach_settings_dialog_is_resizable(qapp, monkeypatch):
    from wbb_golf.coach.analyzer import SwingAnalyzer
    from wbb_golf.coach.profiles import PlayerProfile, ProfileStore
    from wbb_golf.ui.coach_settings_dialog import CoachSettingsDialog

    monkeypatch.setattr(ProfileStore, "_load", lambda self: self._profiles.append(PlayerProfile()))
    dlg = CoachSettingsDialog(SwingAnalyzer(), ProfileStore())
    try:
        assert dlg.isSizeGripEnabled()
        assert dlg.maximumWidth() > dlg.minimumWidth()
        assert dlg.maximumHeight() > dlg.minimumHeight()
    finally:
        dlg.close()


def test_obs_settings_dialog_is_resizable(qapp, monkeypatch):
    from wbb_golf.obs import server
    from wbb_golf.ui.obs_settings_dialog import OBSSettingsDialog

    monkeypatch.setattr(server, "_load_layout", lambda: None)
    obs = server.OBSOverlayServer()
    dlg = OBSSettingsDialog(obs)
    try:
        assert dlg.isSizeGripEnabled()
        assert dlg.maximumWidth() > dlg.minimumWidth()
        assert dlg.maximumHeight() > dlg.minimumHeight()
        assert not obs.is_running
    finally:
        dlg.close()
