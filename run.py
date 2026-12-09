#!/usr/bin/env python3
"""Entry point for Shanktuary Swing Lab — Force Plate Analyzer."""

import argparse
import sys

from PySide6.QtWidgets import QApplication

from wbb_golf.board.simulator import SimulatorBackend
from wbb_golf.ui.main_window import MainWindow


def main():
    from wbb_golf.logging_config import setup_logging
    setup_logging()

    parser = argparse.ArgumentParser(description="Shanktuary Swing Lab — Golf swing force plate analyzer")
    parser.add_argument("--simulate", action="store_true",
                        help="Use synthetic data instead of a real board")
    parser.add_argument("--simulate-bodyweight-kg", type=float, default=80.0,
                        help="Synthetic golfer bodyweight in kg (default: 80)")
    parser.add_argument("--simulate-profile", choices=SimulatorBackend.PROFILES,
                        default="baseline", help="Synthetic swing profile")
    parser.add_argument("--simulate-handedness", choices=SimulatorBackend.HANDEDNESSES,
                        default="right", help="Mirror synthetic pressure shifts for left-handed swings")
    parser.add_argument("--playback", type=str, default=None,
                        help="Replay a recorded CSV file")
    args = parser.parse_args()

    backend = None
    if args.simulate:
        try:
            backend = SimulatorBackend(
                bodyweight_kg=args.simulate_bodyweight_kg,
                profile=args.simulate_profile,
                handedness=args.simulate_handedness,
            )
        except ValueError as exc:
            parser.error(str(exc))

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow(backend=backend, playback_file=args.playback)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
