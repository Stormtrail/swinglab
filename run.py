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
    parser.add_argument("--playback", type=str, default=None,
                        help="Replay a recorded CSV file")
    args = parser.parse_args()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    backend = SimulatorBackend() if args.simulate else None
    window = MainWindow(backend=backend, playback_file=args.playback)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
