"""Registry of all displayable metrics with formatting and color logic."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from . import theme


@dataclass(frozen=True)
class MetricDef:
    """Definition of a single displayable metric tile."""

    key: str           # unique id, e.g. "total_kg"
    label: str         # display label, e.g. "Weight (kg)"
    category: str      # "Force Plate", "Nova Ball", "Nova Club", "Camera/Pose"
    format_fn: Callable[[object], str]   # value -> display text ("--" if None)
    color_fn: Callable[[object], str]    # value -> CSS color ("white" if None)
    width: int = 110   # MetricCell pixel width


# ---------------------------------------------------------------------------
# Helper closures for format_fn / color_fn
# ---------------------------------------------------------------------------

def _fmt(fmt_str: str) -> Callable[[object], str]:
    """Return a formatter that applies fmt_str to a numeric value, '--' if None."""
    def _inner(v: object) -> str:
        if v is None:
            return "--"
        return format(v, fmt_str)
    return _inner


def _fmt_signed(fmt_str: str) -> Callable[[object], str]:
    """Like _fmt but with explicit + sign for positives."""
    def _inner(v: object) -> str:
        if v is None:
            return "--"
        return format(v, fmt_str)
    return _inner


def _fmt_suffix(fmt_str: str, suffix: str) -> Callable[[object], str]:
    """Format with a suffix like 'x' or '°'."""
    def _inner(v: object) -> str:
        if v is None:
            return "--"
        return f"{format(v, fmt_str)}{suffix}"
    return _inner


def _fmt_balance(v: object) -> str:
    """Format (pct_left, pct_right) tuple as 'L/R'."""
    if v is None:
        return "--"
    try:
        left, right = v
        return f"{int(left)}/{int(right)}"
    except (TypeError, ValueError):
        return "--"


def _fmt_phase(v: object) -> str:
    """Phase name string pass-through."""
    if v is None:
        return "--"
    return str(v)


def _const_color(c: str | None) -> Callable[[object], str]:
    """Return a constant color regardless of value. None means theme text color."""
    def _inner(v: object) -> str:
        color = c if c is not None else theme.current_theme()["text"]
        if v is None:
            return theme.current_theme()["text"]
        return color
    return _inner


def _threshold_color(thresholds: list[tuple[float, str]], default: str) -> Callable[[object], str]:
    """Return a color function using sorted (threshold, color) pairs.

    Checks ascending: if value < threshold, returns that color.
    Falls through to *default* if no threshold matched.
    """
    def _inner(v: object) -> str:
        if v is None:
            return theme.current_theme()["text"]
        try:
            val = float(v)
        except (TypeError, ValueError):
            return theme.current_theme()["text"]
        for limit, color in thresholds:
            if val < limit:
                return color
        return default
    return _inner


def _abs_threshold_color(thresholds: list[tuple[float, str]], default: str) -> Callable[[object], str]:
    """Like _threshold_color but uses abs(value)."""
    def _inner(v: object) -> str:
        if v is None:
            return theme.current_theme()["text"]
        try:
            val = abs(float(v))
        except (TypeError, ValueError):
            return theme.current_theme()["text"]
        for limit, color in thresholds:
            if val < limit:
                return color
        return default
    return _inner


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

def _build_registry() -> dict[str, MetricDef]:
    defs: list[MetricDef] = [
        # ---- Force Plate ----
        MetricDef("total_kg", "Weight (kg)", "Force Plate",
                  _fmt(".1f"), _const_color(None)),
        MetricDef("balance_lr", "L / R (%)", "Force Plate",
                  _fmt_balance, _const_color(None)),
        MetricDef("phase", "Phase", "Force Plate",
                  _fmt_phase, _const_color("#00cc66"), width=150),
        MetricDef("cop_speed", "CoP Speed", "Force Plate",
                  _fmt(".0f"),
                  _threshold_color([(100, "#00cc66"), (300, "#cccc00")], "#cc3333")),
        MetricDef("torque_nm", "Torque (Nm)", "Force Plate",
                  _fmt_signed("+.1f"),
                  _abs_threshold_color([(5, "#00cc66"), (15, "#cccc00")], "#cc3333")),
        MetricDef("compression", "Compress.", "Force Plate",
                  _fmt_suffix(".2f", "x"),
                  _threshold_color([(1.2, "#00cc66"), (1.5, "#cccc00")], "#cc3333")),
        MetricDef("pct_left", "Left %", "Force Plate",
                  _fmt(".0f"), _const_color(None)),
        MetricDef("pct_right", "Right %", "Force Plate",
                  _fmt(".0f"), _const_color(None)),
        MetricDef("pct_front", "Front %", "Force Plate",
                  _fmt(".0f"), _const_color(None)),
        MetricDef("pct_back", "Back %", "Force Plate",
                  _fmt(".0f"), _const_color(None)),
        MetricDef("cop_x", "CoP X (mm)", "Force Plate",
                  _fmt(".1f"), _const_color(None)),
        MetricDef("cop_y", "CoP Y (mm)", "Force Plate",
                  _fmt(".1f"), _const_color(None)),
        MetricDef("left_kg", "Left (kg)", "Force Plate",
                  _fmt(".1f"), _const_color(None)),
        MetricDef("right_kg", "Right (kg)", "Force Plate",
                  _fmt(".1f"), _const_color(None)),
        MetricDef("velocity_dx", "Vel dX", "Force Plate",
                  _fmt(".0f"), _const_color(None)),
        MetricDef("velocity_dy", "Vel dY", "Force Plate",
                  _fmt(".0f"), _const_color(None)),
        MetricDef("comp_angle", "Comp Angle", "Force Plate",
                  _fmt_suffix(".0f", "\u00b0"), _const_color(None)),
        MetricDef("stance_width", "Stance (mm)", "Force Plate",
                  _fmt(".0f"), _const_color(None)),
        MetricDef("force_bw", "Force (%BW)", "Force Plate",
                  _fmt_suffix(".0f", "%"),
                  _threshold_color([(120, "#00cc66"), (150, "#cccc00")], "#cc3333")),
        MetricDef("bodyweight_kg", "Body Wt (kg)", "Force Plate",
                  _fmt(".1f"), _const_color(None)),
        MetricDef("rms_sway", "RMS Sway (mm)", "Force Plate",
                  _fmt(".1f"),
                  _threshold_color([(5, "#00cc66"), (15, "#cccc00")], "#cc3333")),
        MetricDef("cop_path_length", "Path Len (mm)", "Force Plate",
                  _fmt(".0f"), _const_color(None)),

        # ---- Nova Ball ----
        MetricDef("ball_speed", "Ball (mph)", "Nova Ball",
                  _fmt(".0f"), _const_color("#66aaff")),
        MetricDef("ball_spin", "Spin (rpm)", "Nova Ball",
                  _fmt(".0f"), _const_color("#66aaff")),
        MetricDef("ball_back_spin", "Back Spin", "Nova Ball",
                  _fmt(".0f"), _const_color("#66aaff")),
        MetricDef("ball_side_spin", "Side Spin", "Nova Ball",
                  _fmt(".0f"), _const_color("#66aaff")),
        MetricDef("ball_spin_axis", "Spin Axis", "Nova Ball",
                  _fmt_suffix(".1f", "\u00b0"), _const_color("#66aaff")),
        MetricDef("ball_hla", "HLA", "Nova Ball",
                  _fmt_suffix(".1f", "\u00b0"), _const_color("#66aaff")),
        MetricDef("ball_vla", "VLA", "Nova Ball",
                  _fmt_suffix(".1f", "\u00b0"), _const_color("#66aaff")),

        # ---- Nova Club ----
        MetricDef("club_speed", "Club (mph)", "Nova Club",
                  _fmt(".0f"), _const_color("#ff6666")),
        MetricDef("club_path", "Club Path", "Nova Club",
                  _fmt_suffix("+.1f", "\u00b0"), _const_color("#ff6666")),
        MetricDef("club_face", "Face Angle", "Nova Club",
                  _fmt_suffix("+.1f", "\u00b0"), _const_color("#ff6666")),
        MetricDef("club_aoa", "AoA", "Nova Club",
                  _fmt_suffix("+.1f", "\u00b0"), _const_color("#ff6666")),
        MetricDef("club_loft", "Loft", "Nova Club",
                  _fmt_suffix(".1f", "\u00b0"), _const_color("#ff6666")),
        MetricDef("club_lie", "Lie", "Nova Club",
                  _fmt_suffix(".1f", "\u00b0"), _const_color("#ff6666")),
        MetricDef("smash_factor", "Smash Factor", "Nova Club",
                  _fmt(".2f"), _const_color("#ff6666")),

        # ---- Camera/Pose ----
        MetricDef("hip_rotation", "Hip Rot.", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("shoulder_rotation", "Shoulder Rot.", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("x_factor", "X-Factor", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("spine_angle", "Spine Angle", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("torso_forward_bend", "Torso Bend", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("torso_side_bend", "Torso Side Bend", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("pelvis_forward_bend", "Pelvis Bend", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("pelvis_side_bend", "Pelvis Side Bend", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("com_sway", "CoM Sway", "Camera/Pose",
                  _fmt_suffix(".0f", "mm"), _const_color("#cc66ff")),
        MetricDef("left_elbow", "L Elbow", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("right_elbow", "R Elbow", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("left_wrist", "L Wrist", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("right_wrist", "R Wrist", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("left_knee_flex", "L Knee Flex", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("right_knee_flex", "R Knee Flex", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("hip_hinge", "Hip Hinge", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("left_arm_torso", "L Arm/Torso", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("right_arm_torso", "R Arm/Torso", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
        MetricDef("spine_vs_vertical", "Spine v. Vertical", "Camera/Pose",
                  _fmt_suffix(".0f", "\u00b0"), _const_color("#cc66ff")),
    ]
    return {d.key: d for d in defs}


METRIC_REGISTRY: dict[str, MetricDef] = _build_registry()

ALL_CATEGORIES = ["Force Plate", "Nova Ball", "Nova Club", "Camera/Pose"]
