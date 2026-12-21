#!/usr/bin/env python3
"""Real-time pointer control: click or drag in the square and the beam follows (mm on the plane).
Usage: python src/gui.py /dev/ttyUSB0 [--name side28] [--range 15] [--laser]
"""
import argparse
import signal
import tkinter as tk

from galvo import Galvo, RunLog, cal_files
from plane_cal import PlaneCalibration

SIZE, PAD = 520, 30          # canvas pixels


class App:
    def __init__(self, root, g, cal, half, allow_laser, run):
        self.root, self.g, self.cal, self.half, self.run = root, g, cal, half, run
        self.target, self.sent = (0.0, 0.0), None
        self.laser = tk.BooleanVar(value=False)
        self.text = tk.StringVar()
        root.title("Galvo pointer")
        self.cv = tk.Canvas(root, width=SIZE, height=SIZE, bg="white", highlightthickness=0)
        self.cv.pack()
        x0, x1, y0, y1 = cal.extent or (-half, half, -half, half)
        self.cv.create_rectangle(*self.px(-half, half), *self.px(half, -half), width=2)
        self.cv.create_rectangle(*self.px(x0, y1), *self.px(x1, y0), outline="gray", dash=(4, 4))
        self.cv.create_line(*self.px(-half, 0), *self.px(half, 0), fill="#ddd")
        self.cv.create_line(*self.px(0, -half), *self.px(0, half), fill="#ddd")
        for x, y in ((-half, -half), (half, half)):
            self.cv.create_text(*self.px(x, y), text=f"({x:g}, {y:g})", fill="black",
                                anchor="nw" if x < 0 else "se")
        self.dot = self.cv.create_oval(0, 0, 0, 0, fill="red", outline="")
        self.cv.bind("<Button-1>", self.mouse)
        self.cv.bind("<B1-Motion>", self.mouse)

        bar = tk.Frame(root)
        bar.pack(fill="x", padx=8, pady=4)
        tk.Label(bar, text="X Y (mm):").pack(side="left")
        self.entry = tk.Entry(bar, width=14)
        self.entry.pack(side="left")
        self.entry.bind("<Return>", self.typed)
        tk.Button(bar, text="Centre", command=lambda: self.set(0, 0)).pack(side="left", padx=6)
        tk.Checkbutton(bar, text="Laser", variable=self.laser, command=self.resend,
                       state="normal" if allow_laser else "disabled").pack(side="right")
        tk.Label(root, textvariable=self.text).pack(pady=(0, 6))

        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, 1), ("Down", 0, -1)):
            self.cv.bind(f"<{key}>", lambda e, dx=dx, dy=dy:
                         self.set(self.target[0] + 0.1 * dx, self.target[1] + 0.1 * dy))
        root.bind("<Escape>", self.laser_off)
        self.cv.focus_set()
        self.tick()

    def px(self, X, Y):
        k = (SIZE - 2 * PAD) / (2 * self.half)
        return SIZE / 2 + X * k, SIZE / 2 - Y * k

    def mouse(self, e):
        self.cv.focus_set()
        k = (SIZE - 2 * PAD) / (2 * self.half)
        self.set((e.x - SIZE / 2) / k, (SIZE / 2 - e.y) / k)

    def typed(self, _):
        try:
            X, Y = (float(v) for v in self.entry.get().replace(",", " ").split())
            if not (abs(X) <= self.half and abs(Y) <= self.half):
                raise ValueError
        except ValueError:
            self.text.set(f"Enter two numbers within +/-{self.half:g}")
            return
        self.set(X, Y)

    def set(self, X, Y):
        h = self.half
        self.target = (max(-h, min(h, X)), max(-h, min(h, Y)))

    def resend(self):
        self.sent = None

    def laser_off(self, _=None):
        self.laser.set(False)
        self.g.laser(False)

    def tick(self):
        """Send only the newest target, so dragging never builds up a queue."""
        want = (*self.target, self.laser.get())
        if want != self.sent:
            X, Y, on = want
            self.sent = want
            if self.cal.reachable(X, Y):
                self.g.goto(*self.cal.to_dac(X, Y), laser=on)
                px, py = self.px(X, Y)
                self.cv.coords(self.dot, px - 6, py - 6, px + 6, py + 6)
                note = "" if self.cal.inside(X, Y) else "  (outside calibration)"
                self.text.set(f"Beam: X = {X:.2f} mm, Y = {Y:.2f} mm{note}")
            else:
                self.text.set(f"({X:.2f}, {Y:.2f}) is not reachable: beam not moved")
        self.root.after(20, self.tick)


def main():
    ap = argparse.ArgumentParser(description="Real-time galvo pointer")
    ap.add_argument("port")
    ap.add_argument("--name", default="", help="calibration set-up name")
    ap.add_argument("--range", type=float, help="half side of the square in mm (default: calibrated square)")
    ap.add_argument("--laser", action="store_true", help="enable the Laser tick box")
    a = ap.parse_args()
    if a.range is not None and not a.range > 0:
        ap.error("--range must be positive")
    a.action, a.args = "gui", []
    run = RunLog(a)
    status, g = "ok", None
    try:
        g = Galvo(a.port, log=run)
        cal = PlaneCalibration.load(cal_files(g.mode, a.name)[0])
        if cal.mode != g.mode:
            raise RuntimeError(f"calibration is for {cal.mode} mode, Nano is in {g.mode} mode")
        half = a.range or (max(abs(v) for v in cal.extent) if cal.extent else 10.0)
        root = tk.Tk()
        failed = []

        def fail(kind, err, tb):          # any error in a callback ends the session safely
            failed.append(err)
            root.quit()

        root.report_callback_exception = fail
        signal.signal(signal.SIGINT, lambda *_: root.quit())
        App(root, g, cal, half, a.laser, run)
        root.mainloop()
        if failed:
            raise failed[0]
    except Exception as e:
        status = "error"
        run.error(f"{type(e).__name__}: {e}")
        raise
    finally:
        try:
            if g:
                g.close()                 # H: laser off, mirrors to centre
        finally:
            run.finish(status)


if __name__ == "__main__":
    main()
