"""Rule engine — runs all fault detection rules against a swing snapshot."""

from __future__ import annotations

from .data_types import SwingSnapshot, Fault
from .rules.weight_shift import (
    check_reverse_pivot,
    check_late_weight_shift,
    check_weight_shift_timing,
)
from .rules.pressure_pattern import (
    check_compression,
    check_balance_at_finish,
    check_pressure_sequence,
)
from .rules.early_extension import check_early_extension
from .rules.loss_of_posture import check_loss_of_posture
from .rules.sway_slide import check_sway, check_slide

# All rule functions: (function, required_data_sets)
# "force_plate" = always available, "pose" = needs camera, "launch" = needs Nova
_ALL_RULES: list[tuple[callable, set[str]]] = [
    # Force plate only
    (check_reverse_pivot, {"force_plate"}),
    (check_late_weight_shift, {"force_plate"}),
    (check_weight_shift_timing, {"force_plate"}),
    (check_compression, {"force_plate"}),
    (check_balance_at_finish, {"force_plate"}),
    (check_pressure_sequence, {"force_plate"}),
    # Pose required
    (check_early_extension, {"pose"}),
    (check_loss_of_posture, {"pose"}),
    (check_sway, {"pose"}),
    # Force plate (slide uses pct_left which is always available)
    (check_slide, {"force_plate"}),
]


class RuleEngine:
    """Evaluates all applicable swing fault rules."""

    def evaluate(self, snapshot: SwingSnapshot,
                 available: set[str] | None = None) -> list[Fault]:
        """Run all rules whose required data is available.

        available: set of data sources present (e.g., {"force_plate", "pose", "launch"}).
                   If None, assumes only "force_plate".
        """
        if available is None:
            available = {"force_plate"}

        faults: list[Fault] = []
        for rule_fn, required in _ALL_RULES:
            if not required <= available:
                continue
            try:
                fault = rule_fn(snapshot)
                if fault is not None:
                    faults.append(fault)
            except Exception:
                pass  # Don't let one rule crash the whole analysis

        # Sort by severity (highest first)
        faults.sort(key=lambda f: f.severity, reverse=True)
        return faults
