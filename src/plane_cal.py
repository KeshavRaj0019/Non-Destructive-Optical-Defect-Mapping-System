#!/usr/bin/env python3
"""plane_cal.py - map points on a flat target plane (mm) to galvo DAC codes (0..4095).

Pure maths: numpy only, no serial port. Shared by galvo.py and the later GUI.
A calibration is a mapping between plane coordinates (X, Y in mm, centre of the square = 0 0)
and DAC codes. It does not care how the plane is tilted, or whether the DAC runs in direct mode
(one quadrant) or shift mode (four quadrants, with the TL084): it is measured once per DAC mode
and per plane position, and stored in a file named after both.

Offline use (no hardware, no serial port):
  python src/plane_cal.py fit data/calibration/points_direct.csv           # compare models, print residuals
  python src/plane_cal.py fit POINTS.csv --model poly2 --out CAL.json      # refit and save
  python src/plane_cal.py eval data/calibration/cal_direct.json 25 -10     # X Y in mm -> DAC codes
  python src/plane_cal.py selftest                                         # simulated scanner + tilted plane
"""
import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

DAC_MAX, MID = 4095, 2048
MODELS = ("poly2", "homography", "poly3")
MIN_POINTS = {"poly2": 6, "homography": 4, "poly3": 10}     # 9 (a 3x3 grid) is the recommended minimum
DEGREE = {"poly2": 2, "poly3": 3}


# ---------- calibration marks ----------
def grid_points(n=3, side_mm=100.0):
    """n x n marks on a square of side side_mm; the centre of the square is (0, 0).
    Serpentine order from the top-left, so the spot never has to jump far between marks."""
    if n < 2:
        raise ValueError("grid must be at least 2 x 2")
    axis = [(-0.5 + i / (n - 1)) * side_mm for i in range(n)]        # left -> right
    out = []
    for r, y in enumerate(reversed(axis)):                             # top row first
        xs = axis if r % 2 == 0 else axis[::-1]
        out += [(x, y) for x in xs]
    return out


# ---------- the two models ----------
def _fit_homography(world, codes):
    """Plane (X, Y) -> code (cx, cy) as a projective map (8 numbers). Exact for a flat plane at any
    tilt when the mirror angle is linear in the code (small angles); least squares in CODE space."""
    s = float(np.abs(world).max()) or 1.0
    Tw = np.array([[1 / s, 0, 0], [0, 1 / s, 0], [0, 0, 1.0]])
    Tc = np.array([[1 / MID, 0, -1.0], [0, 1 / MID, -1.0], [0, 0, 1.0]])
    wn, cn = world / s, (codes - MID) / MID
    weight = np.ones(len(world))
    sol = None
    for _ in range(10):                  # re-weighting turns the algebraic fit into the code-space fit
        rows, rhs = [], []
        for (X, Y), (u, v), k in zip(wn, cn, weight):
            rows.append(np.array([X, Y, 1, 0, 0, 0, -u * X, -u * Y]) * k)
            rhs.append(u * k)
            rows.append(np.array([0, 0, 0, X, Y, 1, -v * X, -v * Y]) * k)
            rhs.append(v * k)
        A = np.array(rows)
        if np.linalg.matrix_rank(A) < 8:
            raise ValueError("calibration points are degenerate (all on one line?)")
        sol = np.linalg.lstsq(A, np.array(rhs), rcond=None)[0]
        den = sol[6] * wn[:, 0] + sol[7] * wn[:, 1] + 1.0
        if np.any(den <= 0.05):
            raise ValueError("homography is singular for these points: check the marks you recorded")
        weight = 1.0 / den
    Hn = np.array([[sol[0], sol[1], sol[2]], [sol[3], sol[4], sol[5]], [sol[6], sol[7], 1.0]])
    H = np.linalg.inv(Tc) @ Hn @ Tw
    return H / H[2, 2]


def _poly_terms(X, Y, deg=2):
    X = np.asarray(X, float)
    Y = np.asarray(Y, float)
    cols = [np.ones_like(X), X, Y, X * X, X * Y, Y * Y]
    if deg >= 3:
        cols += [X ** 3, X * X * Y, X * Y * Y, Y ** 3]
    return np.stack(cols, axis=-1)


def _fit_poly(world, codes, deg):
    """Polynomial plane -> codes, one per axis. Degree 2 (6 terms) absorbs mild keystone and the pincushion of a
    two-mirror scanner and works with a 3x3 grid; degree 3 (10 terms) needs at least a 4x4 grid."""
    s = float(np.abs(world).max()) or 1.0
    A = _poly_terms(world[:, 0] / s, world[:, 1] / s, deg)
    if np.linalg.matrix_rank(A) < A.shape[1]:
        raise ValueError(f"calibration points are degenerate for a degree-{deg} fit")
    cx = np.linalg.lstsq(A, codes[:, 0], rcond=None)[0]
    cy = np.linalg.lstsq(A, codes[:, 1], rcond=None)[0]
    return {"deg": deg, "scale": s, "cx": cx.tolist(), "cy": cy.tolist()}


class PlaneCalibration:
    """kind 'homography': params {"H": 3x3}.  kind 'poly2' / 'poly3': {"deg", "scale", "cx", "cy"}."""

    def __init__(self, kind, mode, params, extent=None, stats=None, meta=None):
        if kind not in MODELS:
            raise ValueError(f"unknown calibration model {kind!r}")
        self.kind, self.mode, self.params = kind, mode, params
        self.extent = extent                       # [xmin, xmax, ymin, ymax] of the calibration marks, mm
        self.stats, self.meta = stats or {}, meta or {}

    # --- fitting ---
    @classmethod
    def fit(cls, world, codes, kind="homography", mode="direct", meta=None, with_loo=True):
        world = np.asarray(world, float).reshape(-1, 2)
        codes = np.asarray(codes, float).reshape(-1, 2)
        if len(world) != len(codes):
            raise ValueError("world and code lists differ in length")
        if len(world) < MIN_POINTS[kind]:
            raise ValueError(f"{kind} needs at least {MIN_POINTS[kind]} points, got {len(world)}")
        if kind == "homography":
            params = {"H": _fit_homography(world, codes).tolist()}
        else:
            params = _fit_poly(world, codes, DEGREE[kind])
        extent = [float(world[:, 0].min()), float(world[:, 0].max()),
                  float(world[:, 1].min()), float(world[:, 1].max())]
        cal = cls(kind, mode, params, extent, meta=meta)
        cal.stats = cal.evaluate(world, codes)
        cal.stats["loo_rms_mm"] = cls.loo_rms_mm(world, codes, kind) if with_loo else None
        return cal

    @classmethod
    def loo_rms_mm(cls, world, codes, kind):
        """Leave-one-out error: refit without each point and see how far off that point lands (mm).
        A mistyped or badly aimed mark shows up here, a plain residual can hide it."""
        n = len(world)
        if n - 1 < MIN_POINTS[kind] + 1:
            return None
        errs = []
        for i in range(n):
            keep = [j for j in range(n) if j != i]
            try:
                sub = cls.fit(world[keep], codes[keep], kind, with_loo=False)
                bx, by = sub.to_world(*codes[i])
            except (ValueError, np.linalg.LinAlgError):
                return None
            errs.append(math.hypot(bx - world[i, 0], by - world[i, 1]))
        return float(np.sqrt(np.mean(np.square(errs))))

    # --- evaluation ---
    def to_dac(self, X, Y):
        """Plane (mm) -> DAC codes (floats, NOT clipped: check reachable())."""
        if self.kind == "homography":
            v = np.asarray(self.params["H"], float) @ np.array([X, Y, 1.0])
            return float(v[0] / v[2]), float(v[1] / v[2])
        s, deg = self.params["scale"], self.params.get("deg", 2)
        t = _poly_terms(X / s, Y / s, deg)
        return float(t @ np.asarray(self.params["cx"])), float(t @ np.asarray(self.params["cy"]))

    def to_world(self, cx, cy):
        """DAC codes -> where the beam lands on the plane (mm). Used for residuals and the GUI."""
        if self.kind == "homography":
            v = np.linalg.inv(np.asarray(self.params["H"], float)) @ np.array([cx, cy, 1.0])
            return float(v[0] / v[2]), float(v[1] / v[2])
        s, deg = self.params["scale"], self.params.get("deg", 2)
        ax, ay = np.asarray(self.params["cx"]), np.asarray(self.params["cy"])
        target = np.array([cx, cy], float)

        def f(p):
            t = _poly_terms(p[0], p[1], deg)
            return np.array([t @ ax, t @ ay])

        p = np.linalg.solve(np.array([[ax[1], ax[2]], [ay[1], ay[2]]]), target - [ax[0], ay[0]])   # linear part first
        for _ in range(30):
            h = 1e-6
            J = np.array([(f(p + [h, 0]) - f(p - [h, 0])) / (2 * h), (f(p + [0, h]) - f(p - [0, h])) / (2 * h)]).T
            d = np.linalg.solve(J, f(p) - target)
            p = p - d
            if np.abs(d).max() < 1e-12:
                break
        return float(p[0] * s), float(p[1] * s)

    def reachable(self, X, Y):
        cx, cy = self.to_dac(X, Y)
        return 0 <= round(cx) <= DAC_MAX and 0 <= round(cy) <= DAC_MAX

    def inside(self, X, Y, tol=0.02):
        """True when (X, Y) lies within the calibrated square (plus tol of its size)."""
        if not self.extent:
            return True
        x0, x1, y0, y1 = self.extent
        mx, my = tol * (x1 - x0), tol * (y1 - y0)
        return x0 - mx <= X <= x1 + mx and y0 - my <= Y <= y1 + my

    def evaluate(self, world, codes):
        world = np.asarray(world, float).reshape(-1, 2)
        codes = np.asarray(codes, float).reshape(-1, 2)
        pred = np.array([self.to_dac(*w) for w in world])
        code_err = pred - codes
        back = np.array([self.to_world(*c) for c in codes])
        mm = np.hypot(*(back - world).T)
        return {"n": int(len(world)),
                "rms_codes": float(np.sqrt(np.mean(np.sum(code_err ** 2, axis=1)))),
                "rms_mm": float(np.sqrt(np.mean(mm ** 2))), "max_mm": float(mm.max()),
                "worst_index": int(mm.argmax()), "per_point_mm": [float(v) for v in mm]}

    # --- storage ---
    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        d = {"kind": self.kind, "mode": self.mode, "extent": self.extent, "params": self.params,
             "stats": self.stats, "meta": self.meta}
        with open(path, "w") as f:
            json.dump(d, f, indent=2)

    @classmethod
    def load(cls, path):
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"{path} not found - run the 'calibrate' action first")
        with open(path) as f:
            d = json.load(f)
        if "kind" not in d and "cx" in d:        # file written by the older galvo.py (plain 2nd-order fit in mm)
            return cls("poly2", d.get("mode", "shift"), {"deg": 2, "scale": 1.0, "cx": d["cx"], "cy": d["cy"]},
                       None, meta={"legacy": True})
        return cls(d["kind"], d["mode"], d["params"], d.get("extent"), d.get("stats"), d.get("meta"))


# ---------- calibration data files ----------
def save_points(path, world, codes, mode, meta_text=""):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        f.write(f"# galvo plane calibration points, mode={mode}. {meta_text}\n")
        w = csv.writer(f)
        w.writerow(["X_mm", "Y_mm", "code_x", "code_y"])
        for (X, Y), (cx, cy) in zip(world, codes):
            w.writerow([f"{X:.3f}", f"{Y:.3f}", int(cx), int(cy)])


def load_points(path):
    world, codes = [], []
    with open(path, newline="") as f:
        for row in csv.reader(f):
            if not row or row[0].strip().startswith("#") or row[0].strip().lower().startswith("x"):
                continue
            world.append((float(row[0]), float(row[1])))
            codes.append((float(row[2]), float(row[3])))
    return world, codes


def mode_from_points_file(path):
    with open(path) as f:
        head = f.readline()
    return "shift" if "mode=shift" in head else "direct"


def report(world, codes, mode, models=MODELS, out=None):
    """Fit every model, print a comparison and the per-point error of each. Returns {kind: cal}."""
    out = out or sys.stdout
    cals = {}
    print(f"{len(world)} points, DAC mode {mode}", file=out)
    print(f"{'model':<11} {'rms (codes)':>11} {'rms (mm)':>9} {'max (mm)':>9} {'leave-one-out (mm)':>19}", file=out)
    for kind in models:
        try:
            cal = PlaneCalibration.fit(world, codes, kind, mode)
        except ValueError as e:
            print(f"{kind:<11} not possible: {e}", file=out)
            continue
        s = cal.stats
        loo = "n/a" if s["loo_rms_mm"] is None else f"{s['loo_rms_mm']:.3f}"
        print(f"{kind:<11} {s['rms_codes']:>11.2f} {s['rms_mm']:>9.3f} {s['max_mm']:>9.3f} {loo:>19}", file=out)
        cals[kind] = cal
    if len(world) <= 9:
        print("(On a 3x3 grid leave-one-out is pessimistic: dropping a corner mark makes the model extrapolate.\n"
              " Use it to compare models, not as the error you will see inside the square.)", file=out)
    for kind, cal in cals.items():
        print(f"\nper-point error, {kind} (mm; the point is where the beam lands vs where it should):", file=out)
        for i, ((X, Y), e) in enumerate(zip(world, cal.stats["per_point_mm"])):
            flag = "  <-- check this mark" if e > 3 * max(cal.stats["rms_mm"], 0.05) and e > 0.3 else ""
            print(f"  {i + 1:>2}  X={X:+8.2f} Y={Y:+8.2f}   {e:6.3f}{flag}", file=out)
    return cals


# ---------- simulation: a real two-mirror scanner and a tilted plane ----------
def _rot(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]),
            "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]),
            "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]


class SimScanner:
    """Ray-traces a beam off two mirrors (separated by `gap` mm) onto a plane tilted by (tilt_a, tilt_b)
    degrees at distance `dist` mm. Mirror angle is linear in the code; `span_deg` of optical deflection
    over the full code range. Only used to test the maths: the real hardware replaces it."""

    def __init__(self, dist=300.0, tilt_a=0.0, tilt_b=0.0, span_deg=20.0, gap=12.0, roll=0.0):
        self.k = (span_deg / 2.0) / DAC_MAX                          # mechanical degrees per code
        self.gap = gap
        # the plane is centred where the beam lands for codes (2048, 2048), as a user would aim it
        _, d2, p2 = self._ray(MID, MID)
        self.Q0 = p2 + dist * d2
        R = _rot("x", tilt_a) @ _rot("z", tilt_b) @ _rot("y", roll)
        self.n, self.u, self.v = R @ np.array([0, -1.0, 0]), R @ np.array([1.0, 0, 0]), R @ np.array([0, 0, 1.0])
        self.n = self.n if self.n @ d2 > 0 else -self.n

    def _ray(self, cx, cy):
        th1, th2 = cx * self.k, cy * self.k
        n1 = _rot("y", th1) @ (np.array([-1.0, 0, 1.0]) / math.sqrt(2))
        n2 = _rot("x", th2) @ (np.array([0, -1.0, 1.0]) / math.sqrt(2))
        d0 = np.array([1.0, 0, 0])
        d1 = d0 - 2 * (d0 @ n1) * n1
        p2 = self.gap * d1
        d2 = d1 - 2 * (d1 @ n2) * n2
        return np.zeros(3), d2, p2

    def hit(self, cx, cy):
        """Plane coordinates (mm) of the spot for these codes."""
        _, d2, p2 = self._ray(cx, cy)
        t = (self.n @ (self.Q0 - p2)) / (self.n @ d2)
        P = p2 + t * d2
        return float((P - self.Q0) @ self.u), float((P - self.Q0) @ self.v)

    def codes_for(self, X, Y):
        """Invert hit() numerically (what a person does when jogging the spot onto a mark)."""
        c = np.array([MID, MID], float)
        for _ in range(60):
            f = np.array(self.hit(*c)) - [X, Y]
            e = 0.5
            J = np.array([(np.array(self.hit(c[0] + e, c[1])) - np.array(self.hit(c[0] - e, c[1]))) / (2 * e),
                          (np.array(self.hit(c[0], c[1] + e)) - np.array(self.hit(c[0], c[1] - e))) / (2 * e)]).T
            d = np.linalg.solve(J, f)
            c = c - d
            if np.abs(d).max() < 1e-9:
                break
        return float(c[0]), float(c[1])


def selftest(out=None):
    """Fit simulated 3x3 / 5x5 grids on planes of several tilts; report the error over a dense test grid."""
    out = out or sys.stdout
    rng = np.random.default_rng(1)
    side = 100.0
    print(f"Simulation: two mirrors 12 mm apart, 20 deg optical span over 0..4095, plane at 300 mm,\n"
          f"calibration square {side:.0f} mm. Error = distance between where the spot should land and where\n"
          f"the calibration says it lands, over a dense 21 x 21 test grid inside the square (mm).\n"
          f"'aim' = random error when jogging the spot onto each mark (mm, 1 sigma).", file=out)
    head = "".join(f"{k + ' rms/max':>22}" for k in MODELS)
    print(f"\n{'tilt (deg)':>11} {'grid':>5} {'aim':>5}{head}", file=out)
    ok = True
    test = [(x, y) for x in np.linspace(-side / 2, side / 2, 21) for y in np.linspace(-side / 2, side / 2, 21)]
    for tilt in (0, 20, 40):
        sim = SimScanner(300.0, tilt, tilt / 2)
        for n in (3, 5):
            for aim in (0.0, 0.3):
                world = grid_points(n, side)
                codes = [sim.codes_for(X + rng.normal(0, aim), Y + rng.normal(0, aim)) for X, Y in world]
                codes = [(round(c[0]), round(c[1])) for c in codes]          # a person can only set whole codes
                cells = []
                for kind in MODELS:
                    if len(world) < MIN_POINTS[kind]:
                        cells.append(f"{'needs 4x4+':>22}")
                        continue
                    cal = PlaneCalibration.fit(world, codes, kind, with_loo=False)
                    err = [math.hypot(*(np.array(sim.hit(*cal.to_dac(X, Y))) - [X, Y])) for X, Y in test]
                    rms, mx = float(np.sqrt(np.mean(np.square(err)))), float(max(err))
                    cells.append(f"{rms:>12.3f} /{mx:>7.3f}")
                    if kind == "poly2" and aim == 0.0 and mx > 1.0:
                        ok = False
                print(f"{tilt:>5}/{tilt // 2:<5} {n}x{n:<3} {aim:>5.1f}" + "".join(cells), file=out)
    print("\nselftest " + ("passed" if ok else "FAILED: the 2nd-order fit is off by more than 1 mm on the simulated scanner"), file=out)
    return ok


def main():
    ap = argparse.ArgumentParser(description="Offline tools for plane calibrations (no hardware needed)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit", help="fit a points CSV, compare the models, print residuals")
    f.add_argument("points")
    f.add_argument("--model", choices=MODELS, help="with --out: which model to save (default homography)")
    f.add_argument("--mode", choices=["direct", "shift"], help="DAC mode of the data (default: read from the file)")
    f.add_argument("--out", help="save the chosen model to this JSON file")
    e = sub.add_parser("eval", help="X Y in mm -> DAC codes using a saved calibration")
    e.add_argument("cal")
    e.add_argument("x", type=float)
    e.add_argument("y", type=float)
    sub.add_parser("selftest", help="simulate a scanner and a tilted plane and check the fit")
    a = ap.parse_args()
    if a.cmd == "fit":
        world, codes = load_points(a.points)
        mode = a.mode or mode_from_points_file(a.points)
        cals = report(world, codes, mode)
        if a.out:
            kind = a.model or "homography"
            if kind not in cals:
                sys.exit(f"{kind} could not be fitted to these points")
            cals[kind].meta.update({"points_file": str(a.points), "fitted": time.strftime("%Y-%m-%d %H:%M:%S")})
            cals[kind].save(a.out)
            print(f"\nSaved {kind} model to {a.out}")
    elif a.cmd == "eval":
        cal = PlaneCalibration.load(a.cal)
        cx, cy = cal.to_dac(a.x, a.y)
        print(f"({a.x}, {a.y}) mm -> codes ({cx:.1f}, {cy:.1f}); reachable: {cal.reachable(a.x, a.y)}; "
              f"inside calibrated square: {cal.inside(a.x, a.y)}")
    elif a.cmd == "selftest":
        sys.exit(0 if selftest() else 1)


if __name__ == "__main__":
    main()
