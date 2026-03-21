"""Demo mode — runs the OBS overlay with simulated swing data (no hardware needed).

Usage:
    python -m wbb_golf.obs.demo

Then open http://localhost:9321 in a browser (or add as OBS Browser Source).
"""

import math
import time

from .server import OBSOverlayServer


def run_demo() -> None:
    server = OBSOverlayServer(port=9321)
    server.start()
    print("OBS Overlay demo running at http://localhost:9321")
    print("Open that URL in your browser or add it as an OBS Browser Source.")
    print("Press Ctrl+C to stop.\n")

    SWING_DURATION = 3.0  # seconds per swing cycle
    t = 0.0
    dt = 0.1  # 10 Hz update

    phases = [
        (0.00, "address"),
        (0.20, "backswing"),
        (0.45, "transition"),
        (0.55, "downswing"),
        (0.65, "impact"),
        (0.75, "follow-through"),
        (0.90, "address"),
    ]

    try:
        while True:
            frac = (t % SWING_DURATION) / SWING_DURATION  # 0..1

            # Determine phase
            phase = "address"
            for threshold, name in phases:
                if frac >= threshold:
                    phase = name

            # Base weight ~80kg with variation during swing
            base_weight = 80.0
            if phase == "downswing":
                compression = 1.3 + 0.2 * math.sin(frac * math.pi * 8)
            elif phase == "impact":
                compression = 1.5
            elif phase == "transition":
                compression = 0.85
            else:
                compression = 1.0 + 0.05 * math.sin(t * 2)

            total_kg = base_weight * compression

            # Weight shift: address=50/50, backswing=right, downswing/impact=left
            if phase == "address":
                pct_left = 50 + 2 * math.sin(t * 1.5)
            elif phase == "backswing":
                shift = (frac - 0.20) / 0.25  # 0→1 over backswing
                pct_left = 50 - 20 * shift
            elif phase == "transition":
                pct_left = 35 + 30 * ((frac - 0.45) / 0.10)
            elif phase in ("downswing", "impact"):
                pct_left = 65 + 10 * math.sin(frac * math.pi * 4)
            elif phase == "follow-through":
                pct_left = 70 + 5 * math.sin(t)
            else:
                pct_left = 50

            pct_left = max(10, min(90, pct_left))
            pct_right = 100 - pct_left

            # CoP position (mm)
            cop_x = (pct_right - pct_left) * 1.5  # positive = right
            if phase == "backswing":
                cop_y = -20 * ((frac - 0.20) / 0.25)  # shift back
            elif phase in ("downswing", "impact"):
                cop_y = 15 + 10 * math.sin(frac * math.pi * 6)  # shift front
            else:
                cop_y = 3 * math.sin(t * 2)

            # CoP speed
            if phase in ("transition", "downswing"):
                cop_speed = 200 + 150 * math.sin(frac * math.pi * 4)
            elif phase == "impact":
                cop_speed = 350
            else:
                cop_speed = 30 + 20 * abs(math.sin(t * 3))

            # Torque
            if phase == "backswing":
                torque = -5 - 8 * ((frac - 0.20) / 0.25)
            elif phase in ("downswing", "impact"):
                torque = 12 + 8 * math.sin(frac * math.pi * 4)
            else:
                torque = 1.5 * math.sin(t * 2)

            values = {
                "total_kg": round(total_kg, 1),
                "pct_left": round(pct_left, 0),
                "pct_right": round(pct_right, 0),
                "phase": phase,
                "cop_x": round(cop_x, 1),
                "cop_y": round(cop_y, 1),
                "cop_speed": round(cop_speed, 0),
                "torque_nm": round(torque, 1),
                "compression": round(compression, 2),
                "force_bw": round(total_kg / base_weight * 100, 0),
                "bodyweight_kg": base_weight,
                "left_kg": round(total_kg * pct_left / 100, 1),
                "right_kg": round(total_kg * pct_right / 100, 1),
                "pct_front": round(55 + cop_y / 3, 0),
                "pct_back": round(45 - cop_y / 3, 0),
                "rms_sway": round(3 + 2 * abs(math.sin(t)), 1),
                "stance_width": 280,
                # Per-sensor data for heatmap
                "sensor_tl": round(total_kg * pct_left / 100 * (55 + cop_y / 3) / 100, 1),
                "sensor_tr": round(total_kg * pct_right / 100 * (55 + cop_y / 3) / 100, 1),
                "sensor_bl": round(total_kg * pct_left / 100 * (45 - cop_y / 3) / 100, 1),
                "sensor_br": round(total_kg * pct_right / 100 * (45 - cop_y / 3) / 100, 1),
            }

            # Simulated skeleton (golf stance, weight shift with swing)
            # Landmarks: [x, y, visibility] — normalized 0..1
            # Only the 33 body landmarks matter, we animate a basic swing
            hip_shift = (pct_left - 50) / 100 * 0.08  # lateral sway
            shoulder_rot = 0.0
            if phase == "backswing":
                shoulder_rot = -0.06 * ((frac - 0.20) / 0.25)
            elif phase in ("downswing", "impact"):
                shoulder_rot = 0.05
            elif phase == "follow-through":
                shoulder_rot = 0.08

            lm = [[0.0, 0.0, 0.0]] * 33  # placeholder for all 33
            # Key joints (x, y, vis) — front-facing golfer
            cx = 0.5 + hip_shift
            lm[11] = [cx - 0.10 + shoulder_rot, 0.30, 1.0]  # left shoulder
            lm[12] = [cx + 0.10 + shoulder_rot, 0.30, 1.0]  # right shoulder
            lm[13] = [cx - 0.15 + shoulder_rot * 1.5, 0.45, 1.0]  # left elbow
            lm[14] = [cx + 0.15 + shoulder_rot * 1.5, 0.45, 1.0]  # right elbow
            lm[15] = [cx - 0.12 + shoulder_rot * 2, 0.58, 1.0]  # left wrist
            lm[16] = [cx + 0.12 + shoulder_rot * 2, 0.58, 1.0]  # right wrist
            lm[23] = [cx - 0.08, 0.55, 1.0]  # left hip
            lm[24] = [cx + 0.08, 0.55, 1.0]  # right hip
            lm[25] = [cx - 0.09, 0.72, 1.0]  # left knee
            lm[26] = [cx + 0.09, 0.72, 1.0]  # right knee
            lm[27] = [cx - 0.10, 0.90, 1.0]  # left ankle
            lm[28] = [cx + 0.10, 0.90, 1.0]  # right ankle
            lm[31] = [cx - 0.12, 0.95, 1.0]  # left foot
            lm[32] = [cx + 0.12, 0.95, 1.0]  # right foot
            values["_landmarks"] = lm

            # Simulate Nova shot data appearing at impact
            if phase == "impact":
                values.update({
                    "ball_speed": 155,
                    "ball_spin": 2800,
                    "ball_vla": 12.5,
                    "ball_hla": -1.2,
                    "club_speed": 108,
                    "club_path": -2.1,
                    "club_face": -0.8,
                })

            server.push(values)

            # Print status line
            print(f"\r  {phase:>15}  |  {total_kg:5.1f} kg  |  L {pct_left:4.0f}% / R {pct_right:4.0f}%  |  "
                  f"CoP ({cop_x:+6.1f}, {cop_y:+6.1f})  |  {cop_speed:4.0f} mm/s  |  "
                  f"Torque {torque:+5.1f} Nm", end="   ")

            t += dt
            time.sleep(dt)

    except KeyboardInterrupt:
        print("\n\nStopping demo...")
        server.stop()


if __name__ == "__main__":
    run_demo()
