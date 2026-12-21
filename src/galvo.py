#!/usr/bin/env python3
"""galvo.py - control the Nano galvo controller from a laptop.

Run from the project root with the venv active:
  python src/galvo.py ports
  python src/galvo.py /dev/ttyUSB0 status
  python src/galvo.py /dev/ttyUSB0 goto 3000 2048 --laser
  python src/galvo.py /dev/ttyUSB0 pattern circle --size 0.3 --pps 8000
  python src/galvo.py /dev/ttyUSB0 calibrate --grid 3 --side-mm 100 --laser   # marks on a plane -> data/calibration/
  python src/galvo.py /dev/ttyUSB0 point 25 -10 --laser          # plane coordinates in mm, needs a calibration
  python src/galvo.py /dev/ttyUSB0 outline --laser               # trace the calibrated square + centre cross
  python src/galvo.py /dev/ttyUSB0 path data/paths/example_square.csv --pps 6000

The laser stays off in EVERY action unless --laser is given. Every run except 'ports' is logged: one file per run in logs/runs/YYYY-MM-DD/ (all serial traffic,
warnings, errors) and one summary row per run in logs/run_index.csv. See logs/README.md.
"""
import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import serial
import serial.tools.list_ports

from plane_cal import MODELS, PlaneCalibration, grid_points, report, save_points

DAC_MAX, CENTER, MAX_PTS = 4095, 2048, 300
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CAL_DIR = PROJECT_ROOT / "data" / "calibration"
LOG_ROOT = PROJECT_ROOT / "logs"
CAL_WARN_FRACTION = 0.01     # warn when the fit error exceeds this fraction of the square's side


# ---------- run logging ----------
class RunLog:
    """One log file per run in logs/runs/YYYY-MM-DD/ and one summary row in logs/run_index.csv."""
    FIELDS = ["start", "duration_s", "action", "args", "port", "mode", "status",
              "errors", "warnings", "first_problem", "log_file"]

    def __init__(self, a):
        self.a, self.t0, self.mode = a, time.time(), ""
        self.errors, self.warnings = [], []
        now = time.localtime(self.t0)
        self.start = time.strftime("%Y-%m-%d %H:%M:%S", now)
        day = LOG_ROOT / "runs" / time.strftime("%Y-%m-%d", now)
        day.mkdir(parents=True, exist_ok=True)
        base = f"{time.strftime('%H%M%S', now)}_{a.action}"
        self.path, n = day / f"{base}.log", 1
        while self.path.exists():
            n += 1
            self.path = day / f"{base}_{n}.log"
        self.f = open(self.path, "w", buffering=1)      # line-buffered: a crash keeps everything so far
        self.write("run", "galvo.py " + " ".join(sys.argv[1:]))
        self.write("run", f"start {self.start}, python {sys.version.split()[0]}")

    def write(self, kind, msg):
        self.f.write(f"{time.time() - self.t0:9.3f}  {kind:<5} {msg}\n")

    def tx(self, text):
        self.write(">", text)

    def rx(self, text):
        self.write("<", text)

    def info(self, msg):
        self.write("info", msg)

    def warn(self, msg):
        self.warnings.append(msg)
        self.write("WARN", msg)

    def error(self, msg):
        if msg not in self.errors:                    # the same failure can surface twice
            self.errors.append(msg)
            self.write("ERROR", msg)

    def finish(self, status):
        dur = time.time() - self.t0
        self.write("end", f"status={status} errors={len(self.errors)} warnings={len(self.warnings)} "
                          f"duration={dur:.1f}s")
        self.f.close()
        index = LOG_ROOT / "run_index.csv"
        new = not index.exists()
        with open(index, "a", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(self.FIELDS)
            first = (self.errors or self.warnings or [""])[0]
            w.writerow([self.start, f"{dur:.1f}", self.a.action, " ".join(self.a.args), self.a.port,
                        self.mode, status, len(self.errors), len(self.warnings), first,
                        self.path.relative_to(PROJECT_ROOT).as_posix()])


class _NoLog:
    """Stand-in when Galvo is used without a RunLog (e.g. from another script)."""
    def __getattr__(self, name):
        return lambda *args, **kw: None


class Galvo:
    def __init__(self, port, baud=115200, log=None):
        self.log = log or _NoLog()
        self.log.info(f"opening {port} at {baud} baud")
        self.ser = serial.Serial(port, baud, timeout=2)   # opening the port resets the Nano
        deadline = time.time() + 6
        while time.time() < deadline:
            line = self.ser.readline()
            if line:
                self.log.rx(line.decode("ascii", "replace").strip())
            if b"ready" in line:
                break
        else:
            self.ser.close()
            raise RuntimeError("No 'ready' from Nano - check port, cable and firmware")
        # Firmware reports how the DAC is wired. Older firmware says nothing: that was always "shift".
        self.mode = "direct" if b"mode=direct" in line else "shift"
        self.center = 0 if self.mode == "direct" else CENTER
        self.log.mode = self.mode
        self.log.info(f"connected, mode={self.mode}, centre code={self.center}")

    def cmd(self, text):
        self.log.tx(text)
        self.ser.write((text + "\n").encode("ascii"))
        reply = self.ser.readline().decode("ascii", "replace").strip()
        self.log.rx(reply)
        if not reply.startswith("ok"):
            msg = f"{text!r} -> {reply!r}" + (" (no reply within 2 s)" if not reply else "")
            self.log.error(msg)
            raise RuntimeError(msg)
        return reply

    @staticmethod
    def clip(v):
        return int(max(0, min(DAC_MAX, round(v))))

    @staticmethod
    def out_of_range(v):
        return not 0 <= round(v) <= DAC_MAX

    def goto(self, x, y, laser=False):
        if self.out_of_range(x) or self.out_of_range(y):
            self.log.warn(f"goto ({x:.0f}, {y:.0f}) is outside 0..{DAC_MAX}: clipped")
        self.cmd(f"P {self.clip(x)} {self.clip(y)} {int(bool(laser))}")

    def laser(self, on):
        self.cmd(f"L {int(bool(on))}")

    def stop(self):
        self.cmd("S")

    def home(self):
        self.cmd("H")

    def status(self):
        return self.cmd("?")

    def load(self, points):
        """points: list of (x_code, y_code, laser_bool)."""
        if len(points) > MAX_PTS:
            raise ValueError(f"{len(points)} points; the Nano holds at most {MAX_PTS}")
        clipped = sum(self.out_of_range(x) or self.out_of_range(y) for x, y, _ in points)
        if clipped:
            self.log.warn(f"{clipped} of {len(points)} points outside 0..{DAC_MAX}: clipped (shape distorted)")
        self.log.info(f"loading {len(points)} points")
        self.cmd("C")
        for x, y, l in points:
            self.cmd(f"A {self.clip(x)} {self.clip(y)} {int(bool(l))}")

    def run(self, pps):
        self.cmd(f"R {int(pps)}")

    def close(self):
        try:
            self.home()
        finally:
            self.ser.close()


# ---------- patterns in normalised units (-1..1) ----------
def to_codes(pts, size=0.5, invert_x=False, invert_y=False):
    out = []
    for u, v, l in pts:
        u = -u if invert_x else u
        v = -v if invert_y else v
        out.append((CENTER + u * size * 2047, CENTER + v * size * 2047, l))
    return out


def circle(n=120):
    return [(math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n), 1) for i in range(n)]


def polygon(verts, per_edge=20, dwell=4):
    out = []
    for i, (x0, y0) in enumerate(verts):
        x1, y1 = verts[(i + 1) % len(verts)]
        out += [(x0 + (x1 - x0) * k / per_edge, y0 + (y1 - y0) * k / per_edge, 1)
                for k in range(per_edge)]
        out += [(x1, y1, 1)] * dwell              # dwell at corners = sharper corners
    return out


def square():
    return polygon([(-1, -1), (1, -1), (1, 1), (-1, 1)])


def lissajous(a=3, b=2, n=280):
    return [(math.sin(a * 2 * math.pi * i / n + math.pi / 2), math.sin(b * 2 * math.pi * i / n), 1)
            for i in range(n)]


def raster(rows=10, per_row=25, blank=8):
    out = []
    for r in range(rows):
        y = -1 + 2 * r / (rows - 1)
        xs = np.linspace(-1, 1, per_row)
        if r % 2:
            xs = xs[::-1]
        out += [(float(x), y, 1) for x in xs]
    x_end, y_end, _ = out[-1]
    out += [(x_end + (-1 - x_end) * k / blank, y_end + (-1 - y_end) * k / blank, 0)
            for k in range(1, blank + 1)]     # blanked return to start
    return out


PATTERNS = {"circle": circle, "square": square, "lissajous": lissajous, "raster": raster}


# ---------- plane calibration: target-plane coordinates (mm) -> DAC codes ----------
# The maths lives in plane_cal.py (homography / polynomial models, storage). Here: the guided procedure.
def cal_files(mode, name=""):
    """(calibration JSON, points CSV) for this DAC mode and plane set-up name. Direct-mode and shift-mode
    calibrations live side by side and the right one is picked from the mode the Nano reports."""
    tag = f"{mode}_{name}" if name else mode
    return CAL_DIR / f"cal_{tag}.json", CAL_DIR / f"points_{tag}.csv"


def gate(points, laser_allowed):
    """Laser flags of a pattern or path only take effect when --laser was given."""
    return [(x, y, bool(l) and laser_allowed) for x, y, l in points]


def predict_codes(marks, codes, target):
    """Where the spot should go for the next mark, from the marks recorded so far (saves jogging)."""
    try:
        n = len(codes)
        if n >= 5:
            cal = PlaneCalibration.fit(marks[:n], codes, "homography", with_loo=False)
            return cal.to_dac(*target)
        if n >= 3:
            A = np.array([[X, Y, 1.0] for X, Y in marks[:n]])
            cx = np.linalg.lstsq(A, np.array([c[0] for c in codes], float), rcond=None)[0]
            cy = np.linalg.lstsq(A, np.array([c[1] for c in codes], float), rcond=None)[0]
            t = np.array([target[0], target[1], 1.0])
            return float(t @ cx), float(t @ cy)
    except (ValueError, np.linalg.LinAlgError):
        pass
    return codes[-1]


def choose_model(request, cals):
    if request != "auto":
        if request not in cals:
            raise SystemExit(f"model {request!r} could not be fitted to these points (see the table above)")
        return request
    scored = [(c.stats["loo_rms_mm"], k) for k, c in cals.items() if c.stats["loo_rms_mm"] is not None]
    if scored:
        return min(scored)[1]          # best leave-one-out error = best at predicting a mark it has not seen
    return "poly2" if "poly2" in cals else next(iter(cals))


def calibrate_plane(g, a, cal_path, points_path):
    marks = grid_points(a.grid, a.side_mm)
    total = len(marks)
    if cal_path.exists() and input(f"{cal_path.name} exists and will be replaced. Continue? [y/N] ").strip().lower() != "y":
        print("Cancelled, nothing changed.")
        return
    print(f"Plane calibration: {a.grid}x{a.grid} marks on a {a.side_mm:g} mm square. Centre of the square = 0 0, "
          f"X to the right, Y up.")
    print("Put the plane in its final position and mark the points first (graph paper works well).")
    print("For each mark: jog the spot onto it, then press r.")
    print("  w/a/s/d + Enter move the spot (repeat a letter to repeat the move, e.g. ddd); + / - change the step")
    print("  g X Y = go to those DAC codes | b = back one mark | q = finish now (6+ marks) | x = abort, nothing saved")
    print("A key that moves the spot the 'wrong' way does not matter: the calibration absorbs it.")
    if g.mode == "direct":
        print("Direct mode: code 0 is the mirror's neutral position and only codes above it are reachable, so"
              " aim the scanner so the whole square lies on the reachable side.")
    codes = []
    x = y = CENTER
    step = 64
    g.goto(x, y, laser=a.laser)
    while len(codes) < total:
        i = len(codes)
        X, Y = marks[i]
        k = input(f"[{x},{y}] step={step}  mark {i + 1}/{total} at X={X:+.1f} Y={Y:+.1f} mm > ").strip().lower()
        if k and set(k) <= set("wasd"):
            for ch in k:
                if ch == "w":
                    y += step
                elif ch == "s":
                    y -= step
                elif ch == "a":
                    x -= step
                else:
                    x += step
        elif k == "+":
            step = min(512, step * 2)
        elif k == "-":
            step = max(1, step // 2)
        elif k == "r":
            codes.append((x, y))
            g.log.info(f"cal mark {len(codes)}/{total}: code ({x}, {y}) = ({X:+.2f}, {Y:+.2f}) mm")
            print(f"  recorded mark {len(codes)}")
            if len(codes) < total:
                x, y = predict_codes(marks, codes, marks[len(codes)])
        elif k == "b":
            if codes:
                x, y = codes.pop()
                g.log.info(f"cal: back to mark {len(codes) + 1}")
            else:
                print("  nothing recorded yet")
        elif k.startswith("g "):
            try:
                x, y = (int(v) for v in k.split()[1:3])
            except ValueError:
                print("  usage: g 2000 1800")
        elif k == "q":
            if len(codes) >= 6:
                break
            print(f"  need at least 6 marks, have {len(codes)}")
        elif k == "x":
            g.laser(False)
            print("Aborted, nothing saved.")
            g.log.warn("calibration aborted by the user")
            return
        elif k:
            print("  unknown key")
        if len(codes) == total:
            break
        x, y = Galvo.clip(x), Galvo.clip(y)
        g.goto(x, y, laser=a.laser)
    g.laser(False)
    world = marks[:len(codes)]
    print()
    cals = report(world, codes, g.mode)
    if not cals:
        raise SystemExit("no model could be fitted: nothing saved")
    kind = choose_model(a.model, cals)
    cal = cals[kind]
    cal.meta.update({"grid": a.grid, "side_mm": a.side_mm, "name": a.name,
                     "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                     "points_file": points_path.relative_to(PROJECT_ROOT).as_posix()})
    save_points(points_path, world, codes, g.mode, f"grid={a.grid}x{a.grid} side_mm={a.side_mm:g} name={a.name or '-'}")
    cal.save(cal_path)
    s = cal.stats
    loo = "n/a" if s["loo_rms_mm"] is None else f"{s['loo_rms_mm']:.3f} mm"
    print(f"\nSaved {kind} model to {cal_path.relative_to(PROJECT_ROOT)} and the marks to "
          f"{points_path.relative_to(PROJECT_ROOT)}")
    print(f"Fit error {s['rms_mm']:.3f} mm rms, worst {s['max_mm']:.3f} mm, leave-one-out {loo}.")
    g.log.info(f"cal saved: model {kind}, {len(codes)} marks, rms {s['rms_mm']:.3f} mm, loo {loo}, "
               f"mode {g.mode}, side {a.side_mm:g} mm, file {cal_path}")
    if s["rms_mm"] > CAL_WARN_FRACTION * a.side_mm:
        msg = (f"calibration fit error {s['rms_mm']:.2f} mm is above {CAL_WARN_FRACTION:.0%} of the square: "
               f"check the marks flagged in the table (mistyped, or the spot was not on the mark)")
        g.log.warn(msg)
        print("  Warning: " + msg)


def outline_points(cal, per_edge=30, dwell=3):
    """The calibrated square's edge plus a centre cross, in plane mm, with blanked moves in between."""
    if not cal.extent:
        raise SystemExit("this calibration file has no extent (older format): run 'calibrate' again")
    x0, x1, y0, y1 = cal.extent
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    pts = []
    for i, (ax, ay) in enumerate(corners):
        bx, by = corners[(i + 1) % 4]
        pts += [(ax + (bx - ax) * k / per_edge, ay + (by - ay) * k / per_edge, 1) for k in range(per_edge)]
        pts += [(bx, by, 1)] * dwell

    def blank(frm, to, n=4):
        return [(frm[0] + (to[0] - frm[0]) * k / n, frm[1] + (to[1] - frm[1]) * k / n, 0) for k in range(1, n + 1)]

    def draw(frm, to, n=15):
        return [(frm[0] + (to[0] - frm[0]) * k / n, frm[1] + (to[1] - frm[1]) * k / n, 1) for k in range(n + 1)]

    pts += blank((x0, y0), (x0, ym)) + draw((x0, ym), (x1, ym))
    pts += blank((x1, ym), (xm, y0)) + draw((xm, y0), (xm, y1))
    pts += blank((xm, y1), (x0, y0))
    return pts


def to_plane_codes(cal, pts):
    """[(X_mm, Y_mm, laser)] -> [(code_x, code_y, laser)]; refuses points the scanner cannot reach."""
    out = []
    for i, (X, Y, l) in enumerate(pts):
        if not cal.reachable(X, Y):
            raise SystemExit(f"point {i + 1} ({X:.1f}, {Y:.1f}) mm needs DAC codes outside 0..{DAC_MAX}: "
                             f"it is outside what the scanner can reach with this set-up")
        cx, cy = cal.to_dac(X, Y)
        out.append((cx, cy, l))
    return out


def run_and_wait(g, pts, pps):
    g.load(pts)
    g.run(pps)
    t = time.time()
    input(f"Running {len(pts)} pts @ {pps} pps - press Enter to stop ")
    g.stop()
    g.log.info(f"pattern ran {time.time() - t:.1f} s")


def move_loop(g, cal, a, run):
    """Keep the port open and move to each typed plane coordinate (mm)."""
    x0, x1, y0, y1 = cal.extent or (0, 0, 0, 0)
    print(f"Calibrated square: X {x0:g}..{x1:g} mm, Y {y0:g}..{y1:g} mm")
    print("Type: X Y (mm) to move, h = centre, q = quit")
    while True:
        try:
            text = input("move> ").strip().lower()
        except EOFError:
            return
        if text == "q":
            return
        if text == "h":
            g.home()
            continue
        try:
            X, Y = (float(v) for v in text.replace(",", " ").split())
            if not (np.isfinite(X) and np.isfinite(Y)):
                raise ValueError
        except ValueError:
            print("  Enter two numbers, for example: 5 -2.5")
            continue
        if not cal.reachable(X, Y):
            run.warn(f"move ({X:g}, {Y:g}) mm is not reachable: skipped")
            print("  Not reachable, beam not moved.")
            continue
        if not cal.inside(X, Y):
            run.warn(f"move ({X:g}, {Y:g}) mm is outside the calibrated square")
            print("  Warning: outside the calibrated square, less accurate.")
        xc, yc = cal.to_dac(X, Y)
        g.goto(xc, yc, laser=a.laser)
        print(f"  at ({X:g}, {Y:g}) mm, DAC codes ({round(xc)}, {round(yc)})")


def main():
    ap = argparse.ArgumentParser(description="Galvo scanner control via Arduino Nano")
    ap.add_argument("port", help="serial port, e.g. /dev/ttyUSB0, or 'ports' to list")
    ap.add_argument("action", nargs="?",
                    choices=["status", "goto", "pattern", "calibrate", "point", "outline", "path", "move"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--size", type=float, default=0.3, help="pattern size 0..1 (default 0.3)")
    ap.add_argument("--pps", type=int, default=6000, help="points per second (100..20000)")
    ap.add_argument("--laser", action="store_true", help="allow the laser to switch on (off in every action by default)")
    ap.add_argument("--cal", default=None,
                    help="calibration file (default: data/calibration/cal_<mode>[_<name>].json)")
    ap.add_argument("--name", default="", help="name of this plane set-up, e.g. tilt1: files become cal_<mode>_<name>.*")
    ap.add_argument("--grid", type=int, default=3, help="calibrate: marks per side (3 = 3x3; 5 gives the best precision)")
    ap.add_argument("--side-mm", type=float, default=100.0, help="calibrate: side of the square of marks, in mm")
    ap.add_argument("--model", choices=["auto"] + list(MODELS), default="auto",
                    help="calibrate: model to save (auto = the one with the best leave-one-out error)")
    ap.add_argument("--invert-x", action="store_true")
    ap.add_argument("--invert-y", action="store_true")
    a = ap.parse_args()

    if a.port == "ports":
        for p in serial.tools.list_ports.comports():
            print(p.device, "-", p.description)
        return

    if a.action is None:
        ap.error("choose an action: status, goto, pattern, calibrate, point, outline, path")
    if a.action == "goto" and len(a.args) < 2:
        ap.error("usage: goto X_CODE Y_CODE [--laser]   (codes 0..4095; centre = 2048, or 0 in direct mode)")
    if a.action == "point" and len(a.args) < 2:
        ap.error("usage: point X_MM Y_MM [--laser]   (plane coordinates, needs a calibration)")
    if a.action == "path" and len(a.args) < 1:
        ap.error("usage: path FILE.csv   (rows: x_mm,y_mm[,laser])")
    if a.action == "pattern" and (len(a.args) < 1 or a.args[0] not in PATTERNS):
        ap.error("usage: pattern {" + ",".join(PATTERNS) + "}")
    if not 100 <= a.pps <= 20000:
        ap.error("--pps must be between 100 and 20000")
    if not 0 < a.size <= 1:
        ap.error("--size must be between 0 and 1")
    if not 2 <= a.grid <= 9:
        ap.error("--grid must be between 2 and 9")
    if a.side_mm <= 0:
        ap.error("--side-mm must be positive")

    run = RunLog(a)
    run.info(f"settings: size={a.size} pps={a.pps} laser={a.laser} invert_x={a.invert_x} "
             f"invert_y={a.invert_y} cal={a.cal} name={a.name!r} grid={a.grid} side_mm={a.side_mm} model={a.model}")
    status = "ok"
    try:
        run_action(a, run)
    except KeyboardInterrupt:
        status = "interrupted"
        run.warn("interrupted by Ctrl-C")
        print("\nInterrupted.")
    except SystemExit as e:
        status = "error"
        run.error(str(e.code))
        raise
    except Exception as e:
        status = "error"
        run.error(str(e) if str(e) in " ".join(run.errors) else f"{type(e).__name__}: {e}")
        raise
    finally:
        run.finish(status)
        print(f"Log: {run.path.relative_to(PROJECT_ROOT)}")
    if status == "interrupted":
        sys.exit(130)


def run_action(a, run):
    g = Galvo(a.port, log=run)
    if g.mode == "direct":
        print("Direct mode (no TL084): code 0 = mirror centre, 4095 = +5 V. Only one quadrant is reachable;"
              " patterns are centred at code 2048.")
    if a.laser:
        print("LASER ENABLED (--laser): eyewear on, beam stop behind the target, lowest power that shows the spot.")
    cal_path, points_path = cal_files(g.mode, a.name)
    if a.cal:
        cal_path = Path(a.cal)
        if cal_path.stem.startswith("cal_"):
            points_path = cal_path.with_name("points_" + cal_path.stem[4:] + ".csv")
        else:
            points_path = cal_path.with_name(cal_path.stem + "_points.csv")
    run.info(f"calibration file {cal_path}")

    def load_cal():
        try:
            cal = PlaneCalibration.load(cal_path)
        except FileNotFoundError as e:
            raise SystemExit(f"{e} (the Nano is in {g.mode} mode; calibrations are kept per mode)")
        if cal.mode != g.mode:          # the finally below still homes and closes the port
            raise SystemExit(f"{cal_path} was made in {cal.mode} mode but the Nano is in {g.mode} mode."
                             " Run 'calibrate' again (or use --cal / --name to pick the right file).")
        return cal

    try:
        if a.action == "status":
            print(g.status())
        elif a.action == "goto":
            g.goto(int(a.args[0]), int(a.args[1]), a.laser)
            input("Holding - press Enter to release ")
        elif a.action == "pattern":
            pts = gate(to_codes(PATTERNS[a.args[0]](), a.size, a.invert_x, a.invert_y), a.laser)
            run_and_wait(g, pts, a.pps)
        elif a.action == "calibrate":
            calibrate_plane(g, a, cal_path, points_path)
        elif a.action == "point":
            cal = load_cal()
            X, Y = float(a.args[0]), float(a.args[1])
            if not cal.inside(X, Y):
                run.warn(f"point ({X:g}, {Y:g}) mm is outside the calibrated square: extrapolating, less accurate")
                print("  Warning: outside the calibrated square, less accurate.")
            if not cal.reachable(X, Y):
                raise SystemExit(f"({X:g}, {Y:g}) mm needs DAC codes outside 0..{DAC_MAX}: not reachable with this set-up")
            xc, yc = cal.to_dac(X, Y)
            g.goto(xc, yc, laser=a.laser)
            print(f"({X:g}, {Y:g}) mm -> DAC codes ({xc:.1f}, {yc:.1f})")
            input("Pointing - press Enter to release ")
        elif a.action == "move":
            move_loop(g, load_cal(), a, run)
        elif a.action == "outline":
            cal = load_cal()
            pts = to_plane_codes(cal, gate(outline_points(cal), a.laser))
            run_and_wait(g, pts, a.pps)
        elif a.action == "path":
            cal = load_cal()
            pts = []
            with open(a.args[0], newline="") as f:
                for row in csv.reader(f):
                    if not row or row[0].strip().startswith("#"):
                        continue
                    laser = int(row[2]) if len(row) > 2 and row[2].strip() else 1
                    pts.append((float(row[0]), float(row[1]), laser))
            run_and_wait(g, to_plane_codes(cal, gate(pts, a.laser)), a.pps)
    finally:
        g.close()


if __name__ == "__main__":
    main()
