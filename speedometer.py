"""
Speedometer GUI — Tkinter
Logic layers:
  1. Data source   — a background thread simulates speed changes
  2. Math layer    — converts speed value to canvas angle
  3. Draw layer    — redraws needle on Tkinter Canvas
  4. Update loop   — .after() polls data and triggers redraw
"""

import tkinter as tk
import math
import threading
import time
import random


# ── 1. CONFIG ──────────────────────────────────────────────────────────────

MIN_SPEED   = 0
MAX_SPEED   = 200          # km/h (or rpm — same logic)
UPDATE_MS   = 50           # redraw every 50 ms (20 fps)

CX, CY      = 300, 260    # canvas center
RADIUS      = 180          # gauge radius
NEEDLE_LEN  = 160          # needle length
ARC_WIDTH   = 18           # thickness of the colored arc zones


# ── 2. MATH LAYER ──────────────────────────────────────────────────────────

def speed_to_angle_rad(speed: float) -> float:
    """
    Map speed [MIN..MAX] → angle in radians.
    The arc goes from 210° (left, 0 speed) to -30° (right, max speed)
    — a 240° sweep typical of car speedometers.
    """
    sweep     = 240                              # total degrees
    start_deg = 210                              # angle at zero (degrees, CCW from 3 o'clock)
    fraction  = speed / (MAX_SPEED - MIN_SPEED)
    deg       = start_deg - fraction * sweep     # decrease CCW as speed increases
    return math.radians(deg)


def angle_to_xy(angle_rad: float, length: float, cx: int, cy: int):
    """Convert polar angle → Cartesian (x, y) from center point."""
    x = cx + length * math.cos(angle_rad)
    y = cy - length * math.sin(angle_rad)        # y-axis inverted in Tkinter
    return x, y


# ── 3. DATA SOURCE (background thread) ─────────────────────────────────────

class SpeedSimulator:
    """
    Replace this class with a real data source:
      - serial.Serial() for OBD-II / hardware sensor
      - socket.recv()   for network stream
      - subprocess      for system metrics (CPU %)
    """
    def __init__(self):
        self.speed   = 0.0
        self._target = 0.0
        self._lock   = threading.Lock()
        self._stop   = threading.Event()

    def start(self):
        t = threading.Thread(target=self._run, daemon=True)
        t.start()

    def get_speed(self) -> float:
        with self._lock:
            return self.speed

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            # Pick a new random target every 2 s
            self._target = random.uniform(0, MAX_SPEED)
            for _ in range(40):                  # glide toward target over 2 s
                if self._stop.is_set():
                    return
                with self._lock:
                    self.speed += (self._target - self.speed) * 0.08
                time.sleep(0.05)


# ── 4. DRAW LAYER ───────────────────────────────────────────────────────────

def draw_static_gauge(canvas: tk.Canvas):
    """Draw the non-moving parts: colored arc zones, tick marks, labels."""

    # --- Colored arc zones (green / yellow / red) ---
    zones = [
        (0,   80,  "#4caf50"),   # green
        (80,  140, "#ffc107"),   # amber
        (140, 200, "#f44336"),   # red
    ]
    for lo, hi, color in zones:
        a_start = math.degrees(speed_to_angle_rad(lo))
        a_end   = math.degrees(speed_to_angle_rad(hi))
        # Tkinter arc: start= from 3 o'clock, extent goes CCW
        canvas.create_arc(
            CX - RADIUS, CY - RADIUS,
            CX + RADIUS, CY + RADIUS,
            start=a_end, extent=(a_start - a_end),
            style=tk.ARC, outline=color,
            width=ARC_WIDTH
        )

    # --- Tick marks and speed labels ---
    for speed in range(0, MAX_SPEED + 1, 20):
        a   = speed_to_angle_rad(speed)
        # major tick
        x0, y0 = angle_to_xy(a, RADIUS - 4,  CX, CY)
        x1, y1 = angle_to_xy(a, RADIUS - 24, CX, CY)
        canvas.create_line(x0, y0, x1, y1, fill="#999", width=2)
        # label
        lx, ly = angle_to_xy(a, RADIUS - 42, CX, CY)
        canvas.create_text(lx, ly, text=str(speed),
                           font=("Helvetica", 9), fill="#aaa")

    # minor ticks (every 10 km/h)
    for speed in range(0, MAX_SPEED + 1, 10):
        if speed % 20 == 0:
            continue
        a   = speed_to_angle_rad(speed)
        x0, y0 = angle_to_xy(a, RADIUS - 4,  CX, CY)
        x1, y1 = angle_to_xy(a, RADIUS - 14, CX, CY)
        canvas.create_line(x0, y0, x1, y1, fill="#555", width=1)

    # --- Unit label ---
    canvas.create_text(CX, CY + 60, text="km/h",
                       font=("Helvetica", 13), fill="#888")

    # --- Center hub ---
    canvas.create_oval(CX - 8, CY - 8, CX + 8, CY + 8,
                       fill="#ccc", outline="")


def update(canvas: tk.Canvas, label_var: tk.StringVar,
           simulator: SpeedSimulator, needle_id: list):
    """
    Called every UPDATE_MS milliseconds.
    Steps:
      1. Read current speed from data source
      2. Delete previous needle
      3. Compute new angle → XY
      4. Draw new needle
      5. Update digital readout
      6. Schedule next call  ← this is the entire loop mechanism
    """
    speed = simulator.get_speed()

    # Remove previous needle (stored by tag or id)
    if needle_id:
        canvas.delete(needle_id[0])

    # Compute tip position
    angle     = speed_to_angle_rad(speed)
    tip_x, tip_y = angle_to_xy(angle, NEEDLE_LEN, CX, CY)

    # Draw new needle
    nid = canvas.create_line(
        CX, CY, tip_x, tip_y,
        fill="#e74c3c", width=3, capstyle=tk.ROUND
    )
    needle_id.clear()
    needle_id.append(nid)

    # Digital readout
    label_var.set(f"{speed:.0f}")

    # ← Schedule next frame (non-blocking — Tkinter keeps the main loop alive)
    canvas.after(UPDATE_MS, update, canvas, label_var, simulator, needle_id)


# ── 5. MAIN ─────────────────────────────────────────────────────────────────

def main():
    root = tk.Tk()
    root.title("Speedometer")
    root.configure(bg="#1a1a2e")
    root.resizable(False, False)

    canvas = tk.Canvas(root, width=600, height=400,
                       bg="#1a1a2e", highlightthickness=0)
    canvas.pack(padx=20, pady=10)

    # Digital speed readout
    speed_var = tk.StringVar(value="0")
    tk.Label(root, textvariable=speed_var,
             font=("Helvetica", 36, "bold"),
             fg="#e74c3c", bg="#1a1a2e").pack()

    # Draw static parts once
    draw_static_gauge(canvas)

    # Start simulator
    sim = SpeedSimulator()
    sim.start()

    # Start the update loop (needle_id is a 1-element list so it's mutable)
    canvas.after(UPDATE_MS, update, canvas, speed_var, sim, [])

    # Clean shutdown
    def on_close():
        sim.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


if __name__ == "__main__":
    main()