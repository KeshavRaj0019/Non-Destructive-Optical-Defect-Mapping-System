#!/usr/bin/env python3
"""raster.py - plan and track a calibrated raster scan (pure Python, no serial, no Tk).

The scan is host-driven and stop-and-go: the laptop sends one calibrated point at a time (plane mm ->
DAC codes through PlaneCalibration), waits `dwell` seconds, then moves on. So at every moment the GUI
knows exactly which point was commanded, and each point can later get a measurement.

  python src/raster.py selftest        # offline check, no hardware
"""
import csv
import math
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SCAN_DIR = PROJECT_ROOT / "data" / "scans"
MIN_DWELL_S = 0.02                     # the GUI loop and the serial round trip cannot go faster
MAX_POINTS = 5000


def axis_positions(lo, hi, pitch):
    """Evenly spaced positions from lo to hi, both edges included, spacing <= pitch."""
    lo, hi = (lo, hi) if lo <= hi else (hi, lo)
    if hi - lo < 1e-9:
        return [lo]
    n = math.ceil((hi - lo) / pitch - 1e-9) + 1
    return [lo + (hi - lo) * i / (n - 1) for i in range(n)]


@dataclass
class Plan:
    """points: (row, col, X_mm, Y_mm) in scan order. row 0 = top (largest Y), col 0 = smallest X."""
    area: tuple
    xs: list
    ys: list
    points: list
    skipped: int = 0                   # grid points the scanner cannot reach (dropped)
    outside_cal: int = 0               # kept, but outside the calibrated square (less accurate)
    serpentine: bool = True
    notes: list = field(default_factory=list)

    @property
    def nrows(self):
        return len(self.ys)

    @property
    def ncols(self):
        return len(self.xs)


def plan_scan(cal, area, pitch_x, pitch_y=None, serpentine=True):
    """Raster over area = (x0, x1, y0, y1) in mm, rows along X, top row first.
    Points the calibration cannot reach (DAC codes outside 0..4095) are dropped and counted."""
    pitch_y = pitch_y or pitch_x
    if not (pitch_x > 0 and pitch_y > 0):
        raise ValueError("pitch must be positive")
    x0, x1, y0, y1 = area
    xs, ys = axis_positions(x0, x1, pitch_x), axis_positions(y0, y1, pitch_y)
    if len(xs) * len(ys) > MAX_POINTS:
        raise ValueError(f"{len(xs)} x {len(ys)} = {len(xs) * len(ys)} points; the limit is {MAX_POINTS}: use a larger pitch")
    pts, skipped, outside = [], 0, 0
    for r, y in enumerate(reversed(ys)):
        cols = list(range(len(xs)))
        if serpentine and r % 2:
            cols.reverse()
        for c in cols:
            X, Y = xs[c], y
            if not cal.reachable(X, Y):
                skipped += 1
                continue
            outside += 0 if cal.inside(X, Y) else 1
            pts.append((r, c, X, Y))
    plan = Plan((min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)), xs, ys, pts, skipped, outside, serpentine)
    if skipped:
        plan.notes.append(f"{skipped} point(s) not reachable with this set-up: dropped")
    if outside:
        plan.notes.append(f"{outside} point(s) outside the calibrated square: less accurate")
    if not pts:
        raise ValueError("no point of this area is reachable")
    return plan


class RasterScan:
    """Scan state machine. The caller polls it; it never touches hardware.
    states: idle -> running <-> paused -> done | aborted"""

    def __init__(self, plan, dwell_s):
        self.plan, self.dwell = plan, max(MIN_DWELL_S, float(dwell_s))
        self.state, self.i = "idle", -1
        self.next_t = self.t_run = self.t_mark = self.active = 0.0
        self.left = 0.0

    @property
    def n(self):
        return len(self.plan.points)

    @property
    def current(self):
        return self.plan.points[self.i] if 0 <= self.i < self.n else None

    def start(self, now):
        self.state, self.i, self.active = "running", -1, 0.0
        self.t_mark, self.next_t = now, now

    def pause(self, now):
        if self.state == "running":
            self.active += now - self.t_mark
            self.left = max(0.0, self.next_t - now)
            self.state = "paused"

    def resume(self, now):
        if self.state == "paused":
            self.t_mark, self.next_t = now, now + self.left
            self.state = "running"

    def abort(self, now):
        if self.state in ("running", "paused"):
            if self.state == "running":
                self.active += now - self.t_mark
            self.state = "aborted"

    def poll(self, now):
        """('move', point) when the next point is due, ('done', None) once after the last dwell, else None."""
        if self.state != "running" or now < self.next_t:
            return None
        if self.i + 1 >= self.n:
            self.active += now - self.t_mark
            self.state = "done"
            return ("done", None)
        self.i += 1
        self.next_t = now + self.dwell
        return ("move", self.plan.points[self.i])

    def elapsed(self, now):
        return self.active + (now - self.t_mark if self.state == "running" else 0.0)

    def eta(self, now):
        """Seconds left, from the measured pace once a few points are done."""
        if self.state in ("done", "aborted") or self.n == 0:
            return 0.0
        done = self.i + 1
        step = self.elapsed(now) / done if done >= 3 else self.dwell
        return max(0.0, (self.n - done) * step + (self.left if self.state == "paused" else max(0.0, self.next_t - now)))


class ScanRecorder:
    """data/scans/scan_<date>_<time>[_<name>].csv, one line per commanded point, flushed at once."""
    FIELDS = ["index", "row", "col", "time_s", "X_mm", "Y_mm", "code_x", "code_y", "laser"]

    def __init__(self, meta="", name="", directory=SCAN_DIR):
        directory.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d_%H%M%S")
        self.path = directory / f"scan_{stamp}{'_' + name if name else ''}.csv"
        self.f = open(self.path, "w", newline="", buffering=1)
        self.f.write(f"# galvo raster scan {stamp}. {meta}\n")
        self.w = csv.writer(self.f)
        self.w.writerow(self.FIELDS)

    def add(self, i, row, col, t, X, Y, cx, cy, laser):
        self.w.writerow([i, row, col, f"{t:.3f}", f"{X:.4f}", f"{Y:.4f}", round(cx), round(cy), int(bool(laser))])

    def close(self):
        if not self.f.closed:
            self.f.close()


def selftest(out=None):
    out = out or sys.stdout
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from plane_cal import PlaneCalibration, SimScanner, grid_points

    sim = SimScanner(300.0, 10.0, 5.0)
    world = grid_points(3, 100.0)
    codes = [tuple(round(v) for v in sim.codes_for(X, Y)) for X, Y in world]
    cal = PlaneCalibration.fit(world, codes, "poly2", with_loo=False)
    ok = True

    def check(cond, msg):
        nonlocal ok
        ok &= bool(cond)
        print(("  ok    " if cond else "  FAIL  ") + msg, file=out)

    xs = axis_positions(-10, 10, 3.0)
    check(xs[0] == -10 and xs[-1] == 10 and max(b - a for a, b in zip(xs, xs[1:])) <= 3.0 + 1e-9, f"axis keeps both edges, spacing <= pitch ({len(xs)} positions)")
    check(axis_positions(5, 5, 1.0) == [5], "zero span gives one position")

    plan = plan_scan(cal, (-10, 10, -10, 10), 2.0)
    check(plan.ncols == 11 and plan.nrows == 11 and len(plan.points) == 121 and plan.skipped == 0, "11 x 11 grid, nothing skipped")
    steps = [abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(plan.points, plan.points[1:])]
    check(max(steps) == 1, "serpentine: every move goes to a neighbouring point")
    check(plan.points[0][:2] == (0, 0) and plan.points[0][3] == 10.0, "starts top-left")
    flat = plan_scan(cal, (-10, 10, -10, 10), 5.0, serpentine=False)
    check(max(abs(a[1] - b[1]) for a, b in zip(flat.points, flat.points[1:])) == flat.ncols - 1, "non-serpentine returns to the left edge")
    far = plan_scan(cal, (-60, 60, -60, 60), 20.0)
    check(far.skipped > 0 and far.outside_cal > 0 and all(cal.reachable(p[2], p[3]) for p in far.points), "unreachable points dropped, outside-calibration points counted")
    try:
        plan_scan(cal, (-10, 10, -10, 10), 0.01)
        check(False, "too many points refused")
    except ValueError:
        check(True, "too many points refused")

    sc = RasterScan(plan_scan(cal, (-1, 1, -1, 1), 1.0), 0.05)       # 3 x 3 = 9 points
    seen, t = [], 100.0
    sc.start(t)
    while sc.state in ("running", "paused"):
        ev = sc.poll(t)
        if ev and ev[0] == "move":
            seen.append(ev[1])
            if len(seen) == 4:
                sc.pause(t)
                check(sc.poll(t + 5) is None and sc.state == "paused", "paused scan does not advance")
                t += 5
                sc.resume(t)
        t += 0.01
    check(len(seen) == 9 and sc.state == "done", "9 points visited, then done")
    check(abs(sc.elapsed(t) - (9 * 0.05)) < 0.05, f"paused time not counted (elapsed {sc.elapsed(t):.2f} s)")
    sc2 = RasterScan(plan, 0.05)
    sc2.start(0.0)
    sc2.poll(0.0)
    sc2.abort(0.1)
    check(sc2.state == "aborted" and sc2.poll(1.0) is None, "abort stops polling")
    print("\nselftest " + ("passed" if ok else "FAILED"), file=out)
    return ok


if __name__ == "__main__":
    if sys.argv[1:] == ["selftest"]:
        sys.exit(0 if selftest() else 1)
    print(__doc__)
