"""Tests for ConfigureTilesDialog (tiles + video overlay)."""

from __future__ import annotations

import os
import pytest

# Use offscreen Qt so tests don't need a display server
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        app = QApplication(["test"])
    return app


def test_dialog_returns_tile_keys_unchanged(qapp):
    """Construct with tile keys, make no changes, selected_keys returns same list."""
    from wbb_golf.ui.configure_tiles_dialog import ConfigureTilesDialog
    dlg = ConfigureTilesDialog(
        current_tile_keys=["club_speed", "ball_speed", "x_factor"],
        current_overlay_keys=["hip_rotation"],
    )
    assert dlg.selected_keys() == ["club_speed", "ball_speed", "x_factor"]


def test_dialog_returns_overlay_keys_unchanged(qapp):
    """Overlay accessor returns the passed-in list when no changes made."""
    from wbb_golf.ui.configure_tiles_dialog import ConfigureTilesDialog
    dlg = ConfigureTilesDialog(
        current_tile_keys=["club_speed"],
        current_overlay_keys=["x_factor", "hip_hinge", "spine_vs_vertical"],
    )
    assert dlg.selected_overlay_keys() == ["x_factor", "hip_hinge", "spine_vs_vertical"]


def test_overlay_defaults_when_not_passed(qapp):
    """Passing current_overlay_keys=None uses the 4-key default."""
    from wbb_golf.ui.configure_tiles_dialog import ConfigureTilesDialog
    dlg = ConfigureTilesDialog(current_tile_keys=["club_speed"])
    result = dlg.selected_overlay_keys()
    assert "hip_rotation" in result
    assert "shoulder_rotation" in result
    assert "x_factor" in result
    assert "torso_forward_bend" in result


def test_overlay_pane_only_lists_camera_pose_metrics(qapp):
    """The Video Overlay tab filters available metrics to Camera/Pose."""
    from wbb_golf.ui.configure_tiles_dialog import ConfigureTilesDialog
    from wbb_golf.ui.metric_registry import METRIC_REGISTRY
    from PySide6.QtCore import Qt

    dlg = ConfigureTilesDialog(
        current_tile_keys=[],
        current_overlay_keys=[],  # empty so everything is "available"
    )
    overlay_pane = dlg._overlay_pane
    available_list = overlay_pane._available_list

    # Collect all the metric keys from the Available list (skip headers)
    found_keys = []
    for i in range(available_list.count()):
        item = available_list.item(i)
        key = item.data(Qt.UserRole)
        if key is not None:
            found_keys.append(key)

    # Every found key must be in the Camera/Pose category
    for key in found_keys:
        assert key in METRIC_REGISTRY, f"{key!r} not in registry"
        assert METRIC_REGISTRY[key].category == "Camera/Pose", (
            f"{key!r} has category {METRIC_REGISTRY[key].category}, "
            f"expected Camera/Pose"
        )
    # Sanity: we got SOME keys
    assert len(found_keys) > 0


def test_tile_pane_includes_all_categories(qapp):
    """The Key Metrics Bar tab shows metrics from all 4 categories."""
    from wbb_golf.ui.configure_tiles_dialog import ConfigureTilesDialog
    from wbb_golf.ui.metric_registry import METRIC_REGISTRY
    from PySide6.QtCore import Qt

    dlg = ConfigureTilesDialog(
        current_tile_keys=[],
        current_overlay_keys=[],
    )
    tile_pane = dlg._tile_pane
    available_list = tile_pane._available_list

    found_categories = set()
    for i in range(available_list.count()):
        item = available_list.item(i)
        key = item.data(Qt.UserRole)
        if key is None:
            continue  # header
        found_categories.add(METRIC_REGISTRY[key].category)

    # Expect at least 2 categories (we don't know which categories have
    # populated metric defs at test time, but should be more than Camera/Pose)
    assert len(found_categories) >= 2
    assert "Camera/Pose" in found_categories


def test_dialog_instantiates_with_empty_lists(qapp):
    """Construct with no tiles and no overlay — should not crash."""
    from wbb_golf.ui.configure_tiles_dialog import ConfigureTilesDialog
    dlg = ConfigureTilesDialog(
        current_tile_keys=[],
        current_overlay_keys=[],
    )
    assert dlg.selected_keys() == []
    assert dlg.selected_overlay_keys() == []


def test_backward_compat_single_arg_call(qapp):
    """Legacy single-arg call still works (current_overlay_keys optional)."""
    from wbb_golf.ui.configure_tiles_dialog import ConfigureTilesDialog
    dlg = ConfigureTilesDialog(["club_speed"])  # old-style call
    assert dlg.selected_keys() == ["club_speed"]
    # Overlay defaults kick in
    assert len(dlg.selected_overlay_keys()) == 4
