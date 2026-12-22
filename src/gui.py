#!/usr/bin/env python3
"""Galvo scanner dashboard (Tkinter, dark mode): pointer control + calibrated raster scan with live monitoring.

Usage: python src/gui.py /dev/ttyUSB0 [--name side28] [--range 15] [--laser]
       python src/gui.py demo          # no hardware, no serial port: preview the dashboard

The spot position shown is the CALIBRATED POSITION OF THE LAST DAC CODE THE NANO ACKNOWLEDGED (open loop):
its accuracy is the calibration's (fit rms in the panel). Driver J4 feedback is not wired yet.
Keys: arrows nudge 0.1 mm (Shift 1 mm), Space pause/resume scan, Esc stop scan + laser off, C centre.
hello world
"""
import argparse
import re
import signal
import time
import tkinter as tk
from collections import deque
from tkinter import font as tkfont
from tkinter import messagebox, ttk

from galvo import DAC_MAX, Galvo, RunLog, _NoLog, cal_files
from gui_cal import CalSession, ask_params
from plane_cal import PlaneCalibration
from raster import MIN_DWELL_S, RasterScan, ScanRecorder, plan_scan

C = dict(bg="#08090a", canvas="#060606", card="#121417", line="#262a30", field="#0a0c0e", text="#e8eaed",
         dim="#8a9099", accent="#2dd4bf", ok="#34d399", warn="#fbbf24", bad="#f87171",
         major="#7c7c7c", minor="#2c2c2c", plan="#3a4048", seen="#0f9488")
MARGIN, TRAIL_ITEMS, HIST_S = 36, 96, 10.0


def mix(a, b, t):
    """Colour a -> b by t in 0..1 (hex strings)."""
    t = max(0.0, min(1.0, t))
    ca, cb = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def mmss(s):
    s = int(round(max(0, s)))
    return f"{s // 60}:{s % 60:02d}"


def pick(root, names, default):
    have = set(tkfont.families(root))
    return next((n for n in names if n in have), default)


class DemoGalvo:
    """Stand-in for Galvo when no hardware is attached (python src/gui.py demo)."""
    mode, center = "direct", 0

    def __init__(self):
        self.x = self.y = 0
        self.on = False

    def goto(self, x, y, laser=False):
        time.sleep(0.002)
        self.x, self.y, self.on = Galvo.clip(x), Galvo.clip(y), bool(laser)

    def laser(self, on):
        self.on = bool(on)

    def status(self):
        return f"ok run=0 n=0 x={self.x} y={self.y} mode=direct"

    def close(self):
        pass


class App:
    def __init__(self, root, g, cal, half, allow_laser, run, demo=False):
        self.root, self.g, self.cal, self.half, self.run, self.demo = root, g, cal, half, run, demo
        self.target, self.sent, self.pos, self.codes = (0.0, 0.0), None, None, None
        self.trail, self.hist = deque(), deque()
        self.scan, self.plan, self.rec, self.plan_items = None, None, None, []
        self.cmd_times, self.latency, self.last_hb, self.sync = deque(), 0.0, 0.0, None
        self.t_scan0, self.size, self.preview_job, self.last_hist = 0.0, 0, None, 0.0
        self.laser = tk.BooleanVar(value=False)
        self.serp = tk.BooleanVar(value=True)
        self.spot_r = tk.DoubleVar(value=2.5)
        self.trail_s = tk.DoubleVar(value=0.4)
        self.allow_laser = allow_laser
        self.calib = None

        self.ui = pick(root, ("Inter", "Ubuntu", "Segoe UI", "DejaVu Sans"), "TkDefaultFont")
        self.mono = pick(root, ("JetBrains Mono", "Ubuntu Mono", "DejaVu Sans Mono", "Consolas"), "TkFixedFont")
        self.build()
        self.refresh_preview()
        root.bind("<Escape>", self.panic)
        root.bind("<space>", self.space)
        self.tick()
        self.render()
        self.beat()

    # ---------------------------------------------------------------- layout
    def build(self):
        r = self.root
        r.title("Galvo scanner - dashboard" + ("  [DEMO: no hardware]" if self.demo else ""))
        r.configure(bg=C["bg"])
        r.columnconfigure(0, weight=1)
        r.rowconfigure(0, weight=1)
        h = min(820, r.winfo_screenheight() - 90)
        r.geometry(f"1220x{h}")
        r.minsize(1000, 640)
        st = ttk.Style(r)
        st.theme_use("clam")
        st.configure("D.Horizontal.TProgressbar", troughcolor=C["field"], background=C["accent"],
                     bordercolor=C["card"], lightcolor=C["accent"], darkcolor=C["accent"], thickness=6)
        st.configure("D.Horizontal.TScale", background="#4b5560", troughcolor=C["field"], bordercolor=C["card"],
                     lightcolor="#4b5560", darkcolor="#4b5560")
        st.map("D.Horizontal.TScale", background=[("active", C["accent"])], lightcolor=[("active", C["accent"])],
               darkcolor=[("active", C["accent"])])
        self.f_cap, self.f_txt = (self.ui, 8, "bold"), (self.ui, 9)
        self.f_big, self.f_mono = (self.mono, 24, "bold"), (self.mono, 9)

        left = tk.Frame(r, bg=C["bg"])
        left.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=14)
        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)
        head = tk.Frame(left, bg=C["bg"])
        head.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        tk.Label(head, text="GALVO SCANNER", bg=C["bg"], fg=C["text"], font=(self.ui, 15, "bold")).pack(side="left")
        tk.Label(head, text="  optical defect mapping", bg=C["bg"], fg=C["dim"], font=self.f_txt).pack(side="left", pady=(5, 0))
        self.pill = tk.Label(head, text="IDLE", bg=C["line"], fg=C["text"], font=(self.ui, 9, "bold"), padx=12, pady=3)
        self.pill.pack(side="right")
        self.cv = tk.Canvas(left, bg=C["canvas"], highlightthickness=1, highlightbackground=C["line"], width=640, height=640)
        self.cv.grid(row=1, column=0, sticky="nsew")
        bar = tk.Frame(left, bg=C["bg"])
        bar.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        self.v_link, self.v_msg = tk.StringVar(), tk.StringVar()
        self.l_msg = tk.Label(bar, textvariable=self.v_msg, bg=C["bg"], fg=C["dim"], font=self.f_txt, anchor="w")
        self.l_msg.pack(fill="x")
        tk.Label(bar, textvariable=self.v_link, bg=C["bg"], fg=C["dim"], font=self.f_mono, anchor="w").pack(fill="x")
        self.cv.bind("<Configure>", lambda e: self.layout())
        self.cv.bind("<Button-1>", self.mouse)
        self.cv.bind("<B1-Motion>", self.mouse)
        for key, dx, dy in (("Left", -1, 0), ("Right", 1, 0), ("Up", 0, 1), ("Down", 0, -1)):
            self.cv.bind(f"<{key}>", lambda e, dx=dx, dy=dy: self.nudge(dx, dy, e.state & 1))
            self.cv.bind(f"<Shift-{key}>", lambda e, dx=dx, dy=dy: self.nudge(dx, dy, True))
        self.cv.bind("c", lambda e: self.set(0, 0))

        side = tk.Frame(r, bg=C["bg"], width=350)
        side.grid(row=0, column=1, sticky="ns", padx=(8, 16), pady=14)
        side.grid_propagate(False)

        b = self.card(side, "Spot position  (commanded, calibrated)")
        self.v_x, self.v_y, self.v_codes, self.v_sync, self.v_cal = (tk.StringVar(value="--") for _ in range(5))
        row = tk.Frame(b, bg=C["card"])
        row.pack(fill="x")
        for lab, var in (("X mm", self.v_x), ("Y mm", self.v_y)):
            col = tk.Frame(row, bg=C["card"])
            col.pack(side="left", expand=True, fill="x")
            tk.Label(col, text=lab, bg=C["card"], fg=C["dim"], font=self.f_cap).pack(anchor="w")
            tk.Label(col, textvariable=var, bg=C["card"], fg=C["accent"], font=self.f_big).pack(anchor="w")
        tk.Label(b, textvariable=self.v_codes, bg=C["card"], fg=C["text"], font=self.f_mono).pack(anchor="w", pady=(6, 0))
        self.l_sync = tk.Label(b, textvariable=self.v_sync, bg=C["card"], fg=C["dim"], font=self.f_mono)
        self.l_sync.pack(anchor="w")
        tk.Label(b, textvariable=self.v_cal, bg=C["card"], fg=C["dim"], font=self.f_mono).pack(anchor="w")
        self.set_cal_label()
        self.b_cal = self.button(b, "Calibrate...", self.open_calibration, "ghost")
        self.b_cal.pack(anchor="w", pady=(6, 0))

        b = self.card(side, "Raster scan")
        self.side, self.raster_card = side, b.master
        x0, x1, y0, y1 = self.cal.extent or (-self.half, self.half, -self.half, self.half)
        pitch = max(0.1, round((x1 - x0) / 20, 1))
        self.sv = {k: tk.StringVar(value=v) for k, v in dict(
            x0=f"{x0:g}", x1=f"{x1:g}", y0=f"{y0:g}", y1=f"{y1:g}", pitch=f"{pitch:g}", dwell="50").items()}
        g = tk.Frame(b, bg=C["card"])
        g.pack(fill="x")
        for rr, (lab, a, c2) in enumerate((("X (mm)", "x0", "x1"), ("Y (mm)", "y0", "y1"))):
            tk.Label(g, text=lab, bg=C["card"], fg=C["dim"], font=self.f_txt, width=8, anchor="w").grid(row=rr, column=0, pady=2)
            self.field(g, self.sv[a], 7).grid(row=rr, column=1, padx=2)
            tk.Label(g, text="to", bg=C["card"], fg=C["dim"], font=self.f_txt).grid(row=rr, column=2, padx=4)
            self.field(g, self.sv[c2], 7).grid(row=rr, column=3, padx=2)
        tk.Label(g, text="Pitch (mm)", bg=C["card"], fg=C["dim"], font=self.f_txt, anchor="w").grid(row=2, column=0, pady=2, sticky="w")
        self.field(g, self.sv["pitch"], 7).grid(row=2, column=1, padx=2)
        tk.Label(g, text="Dwell ms", bg=C["card"], fg=C["dim"], font=self.f_txt).grid(row=2, column=2, padx=(8, 4))
        self.field(g, self.sv["dwell"], 7).grid(row=2, column=3, padx=2)
        self.check(b, "Serpentine (no fly-back)", self.serp, self.refresh_preview).pack(anchor="w", pady=(4, 0))
        self.v_plan = tk.StringVar()
        self.l_plan = tk.Label(b, textvariable=self.v_plan, bg=C["card"], fg=C["text"], font=self.f_mono, justify="left", anchor="w")
        self.l_plan.pack(fill="x", pady=(6, 4))
        self.bar = ttk.Progressbar(b, style="D.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(fill="x")
        self.v_prog = tk.StringVar(value="Not started")
        tk.Label(b, textvariable=self.v_prog, bg=C["card"], fg=C["dim"], font=self.f_mono, anchor="w").pack(fill="x", pady=(4, 6))
        btns = tk.Frame(b, bg=C["card"])
        btns.pack(fill="x")
        self.b_start = self.button(btns, "Start", self.start_scan, "primary")
        self.b_pause = self.button(btns, "Pause", self.toggle_pause, "ghost")
        self.b_stop = self.button(btns, "Stop", self.stop_scan, "danger")
        for w in (self.b_start, self.b_pause, self.b_stop):
            w.pack(side="left", expand=True, fill="x", padx=2)

        b = self.card(side, "Manual / laser / display")
        self.manual_card = b.master
        row = tk.Frame(b, bg=C["card"])
        row.pack(fill="x")
        tk.Label(row, text="Go to X Y (mm)", bg=C["card"], fg=C["dim"], font=self.f_txt).pack(side="left")
        self.entry = self.field(row, tk.StringVar(), 11)
        self.entry.pack(side="left", padx=6)
        self.entry.bind("<Return>", self.typed)
        self.button(row, "Centre", lambda: self.set(0, 0), "ghost").pack(side="left")
        row = tk.Frame(b, bg=C["card"])
        row.pack(fill="x", pady=(8, 0))
        self.check(row, "Laser", self.laser, self.on_laser, self.allow_laser).pack(side="left")
        self.l_laser = tk.Label(row, text="OFF (safe)", bg=C["card"], fg=C["ok"], font=(self.mono, 9, "bold"))
        self.l_laser.pack(side="right")
        for lab, var, lo, hi in (("Spot size (px)", self.spot_r, 1.0, 6.0), ("Trail (s)", self.trail_s, 0.0, 1.5)):
            row = tk.Frame(b, bg=C["card"])
            row.pack(fill="x", pady=(6, 0))
            tk.Label(row, text=lab, bg=C["card"], fg=C["dim"], font=self.f_txt, width=14, anchor="w").pack(side="left")
            ttk.Scale(row, from_=lo, to=hi, variable=var, style="D.Horizontal.TScale").pack(side="left", fill="x", expand=True)

        b = self.card(side, f"X / Y over the last {HIST_S:g} s")
        self.chart = tk.Canvas(b, bg=C["field"], height=62, highlightthickness=0)
        self.chart.pack(fill="x")
        self.ch_x = self.chart.create_line(0, 0, 0, 0, fill=C["accent"], width=1.5)
        self.ch_y = self.chart.create_line(0, 0, 0, 0, fill=C["warn"], width=1.5)
        self.cv.focus_set()

    def card(self, parent, title):
        outer = tk.Frame(parent, bg=C["card"], highlightbackground=C["line"], highlightthickness=1)
        outer.pack(fill="x", pady=(0, 8))
        tk.Label(outer, text=title.upper(), bg=C["card"], fg=C["dim"], font=self.f_cap).pack(anchor="w", padx=12, pady=(7, 4))
        body = tk.Frame(outer, bg=C["card"])
        body.pack(fill="x", padx=12, pady=(0, 9))
        return body

    def field(self, parent, var, width):
        e = tk.Entry(parent, textvariable=var, width=width, bg=C["field"], fg=C["text"], insertbackground=C["text"],
                     relief="flat", highlightthickness=1, highlightbackground=C["line"], highlightcolor=C["accent"],
                     font=self.f_mono)
        e.bind("<KeyRelease>", lambda _e: self.schedule_preview())
        return e

    def check(self, parent, text, var, cmd, enabled=True):
        return tk.Checkbutton(parent, text=text, variable=var, command=cmd, bg=C["card"], fg=C["text"],
                              selectcolor=C["field"], activebackground=C["card"], activeforeground=C["text"],
                              highlightthickness=0, bd=0, font=self.f_txt, takefocus=0,
                              state="normal" if enabled else "disabled", disabledforeground=C["dim"])

    def button(self, parent, text, cmd, kind):
        bg, fg, hov = {"primary": (C["accent"], "#04110f", "#5eead4"), "danger": ("#3b1a1a", C["bad"], "#4d2020"),
                       "ghost": ("#1c2024", C["text"], "#262b31")}[kind]
        b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, activebackground=hov, activeforeground=fg,
                      relief="flat", bd=0, padx=10, pady=6, font=(self.ui, 9, "bold"), cursor="hand2",
                      disabledforeground=C["dim"], highlightthickness=0, takefocus=0)
        b.look = (bg, fg)
        b.bind("<Enter>", lambda e: b["state"] == "normal" and b.configure(bg=hov))
        b.bind("<Leave>", lambda e: b.configure(bg=bg if b["state"] == "normal" else "#1a1d21"))
        return b

    @staticmethod
    def enable(b, on):
        b.configure(state="normal" if on else "disabled", bg=b.look[0] if on else "#1a1d21")

    # ---------------------------------------------------------------- grid canvas
    def layout(self):
        w, h = self.cv.winfo_width(), self.cv.winfo_height()
        side = min(w, h) - 2 * MARGIN
        if side < 100:
            return
        self.k = side / (2 * self.half)
        self.ox, self.oy = (w - side) / 2, (h - side) / 2
        self.size = (w, h)
        self.draw_static()

    def px(self, X, Y):
        return self.ox + (X + self.half) * self.k, self.oy + (self.half - Y) * self.k

    def mm(self, x, y):
        return (x - self.ox) / self.k - self.half, self.half - (y - self.oy) / self.k

    def draw_static(self):
        cv, hf = self.cv, self.half
        cv.delete("all")
        step = 2 * hf / 40                                        # 4 major cells x 10 minor cells, as in the reference
        for i in range(41):
            major = i % 10 == 0
            a, b = self.px(-hf + i * step, hf), self.px(-hf + i * step, -hf)
            c, d = self.px(-hf, hf - i * step), self.px(hf, hf - i * step)
            kw = dict(fill=C["major"] if major else C["minor"], width=2 if major else 1)
            cv.create_line(*a, *b, **kw)
            cv.create_line(*c, *d, **kw)
            if major:
                v = -hf + i * step
                cv.create_text(a[0], b[1] + 14, text=f"{round(v, 6) + 0:g}", fill=C["dim"], font=(self.mono, 8))
                cv.create_text(c[0] - 8, c[1], text=f"{round(hf - i * step, 6) + 0:g}", fill=C["dim"], font=(self.mono, 8), anchor="e")
        cv.create_rectangle(*self.px(-hf, hf), *self.px(hf, -hf), outline=C["major"], width=3)
        cv.create_text(self.ox + 2 * hf * self.k, self.oy + 2 * hf * self.k + 26, text="mm", fill=C["dim"], font=(self.mono, 8), anchor="e")
        if self.cal.extent and any(abs(abs(v) - hf) > 1e-6 for v in self.cal.extent):
            x0, x1, y0, y1 = self.cal.extent
            cv.create_rectangle(*self.px(x0, y1), *self.px(x1, y0), outline=C["accent"], dash=(5, 4))
        self.area_item = cv.create_rectangle(0, 0, 0, 0, outline=C["accent"], dash=(2, 4), state="hidden")
        self.plan_items = []
        self.rebuild_plan_items()
        self.ch = (cv.create_line(0, 0, 0, 0, fill="#1b4f4a", dash=(2, 4), tags="dyn"),
                   cv.create_line(0, 0, 0, 0, fill="#1b4f4a", dash=(2, 4), tags="dyn"))
        self.trail_items = [cv.create_line(0, 0, 0, 0, state="hidden", capstyle="round", tags="dyn") for _ in range(TRAIL_ITEMS)]
        self.mark = (cv.create_polygon(0, 0, 0, 0, 0, 0, fill=C["accent"], tags="dyn"),
                     cv.create_polygon(0, 0, 0, 0, 0, 0, fill=C["accent"], tags="dyn"))
        self.halo = cv.create_oval(0, 0, 0, 0, width=1, tags="dyn")
        self.core = cv.create_oval(0, 0, 0, 0, width=0, tags="dyn")
        self.show_area()
        if self.calib:
            self.calib.draw_cal()

    def rebuild_plan_items(self):
        for it in self.plan_items:
            self.cv.delete(it)
        self.plan_items = []
        if not self.plan or not hasattr(self, "k"):
            return
        n = len(self.plan.points)
        done = self.scan.i + 1 if self.scan else 0
        for j, (_, _, X, Y) in enumerate(self.plan.points):
            x, y = self.px(X, Y)
            self.plan_items.append(self.cv.create_oval(x - 1.5, y - 1.5, x + 1.5, y + 1.5, width=0,
                                                       fill=C["seen"] if j < done else C["plan"]))
        self.cv.tag_raise("dyn")

    def show_area(self):
        if self.plan and hasattr(self, "area_item"):
            x0, x1, y0, y1 = self.plan.area
            self.cv.coords(self.area_item, *self.px(x0, y1), *self.px(x1, y0))
            self.cv.itemconfigure(self.area_item, state="normal")
        elif hasattr(self, "area_item"):
            self.cv.itemconfigure(self.area_item, state="hidden")

    # ---------------------------------------------------------------- manual control
    @property
    def scanning(self):
        return bool(self.scan and self.scan.state in ("running", "paused"))

    @property
    def busy(self):
        return bool(self.calib or self.scanning)

    def set_cal_label(self):
        s = self.cal.stats or {}
        self.v_cal.set(f"{self.cal.kind} | {self.cal.mode} mode | fit {s.get('rms_mm', float('nan')):.2f} mm rms")

    def open_calibration(self):
        if self.busy or self.demo:
            return
        p = ask_params(self, C)
        if p:
            CalSession(self, C, p).begin()

    def apply_calibration(self, cal):
        """Switch to a freshly saved calibration: grid size, scan area and spot follow it."""
        self.cal = cal
        self.set_cal_label()
        if cal.extent:
            x0, x1, y0, y1 = cal.extent
            self.half = max(abs(v) for v in cal.extent)
            for k, v in dict(x0=x0, x1=x1, y0=y0, y1=y1, pitch=max(0.1, round((x1 - x0) / 20, 1))).items():
                self.sv[k].set(f"{v:g}")
        self.trail.clear()
        self.hist.clear()
        self.pos = self.codes = None
        self.target, self.sent = (0.0, 0.0), None
        self.layout()
        self.refresh_preview()

    def mouse(self, e):
        self.cv.focus_set()
        if not self.busy and hasattr(self, "k"):
            self.set(*self.mm(e.x, e.y))

    def nudge(self, dx, dy, big):
        if not self.busy:
            f = 1.0 if big else 0.1
            self.set(self.target[0] + f * dx, self.target[1] + f * dy)

    def typed(self, _):
        try:
            X, Y = (float(v) for v in self.entry.get().replace(",", " ").split())
            if not (abs(X) <= self.half and abs(Y) <= self.half):
                raise ValueError
        except ValueError:
            return self.say(f"Enter two numbers within +/-{self.half:g}", "bad")
        if self.busy:
            return self.say("Scan running: stop it first", "warn")
        self.set(X, Y)

    def set(self, X, Y):
        if not self.busy:
            h = self.half
            self.target = (max(-h, min(h, X)), max(-h, min(h, Y)))

    def on_laser(self):
        if not self.laser.get():
            self.g.laser(False)
        self.sent = None
        if self.calib:
            self.calib.resend()
        self.l_laser.configure(text="ON" if self.laser.get() else "OFF (safe)", fg=C["bad"] if self.laser.get() else C["ok"])

    def panic(self, _=None):
        """Esc: scan aborted, laser off."""
        self.laser.set(False)
        self.on_laser()                                            # sends L 0
        if self.scanning:
            self.stop_scan()

    def space(self, _):
        if self.scanning and not isinstance(self.root.focus_get(), tk.Entry):
            self.toggle_pause()

    # ---------------------------------------------------------------- the raster scan
    def read_params(self):
        try:
            v = {k: float(s.get().replace(",", ".")) for k, s in self.sv.items()}
        except ValueError:
            raise ValueError("Scan fields must be numbers")
        if min(v["pitch"], v["dwell"]) <= 0:
            raise ValueError("Pitch and dwell must be positive")
        if any(abs(v[k]) > self.half + 1e-9 for k in ("x0", "x1", "y0", "y1")):
            raise ValueError(f"Area must stay within +/-{self.half:g} mm (the grid)")
        return (v["x0"], v["x1"], v["y0"], v["y1"]), v["pitch"], max(MIN_DWELL_S, v["dwell"] / 1000)

    def schedule_preview(self):
        if self.preview_job:
            self.root.after_cancel(self.preview_job)
        self.preview_job = self.root.after(250, self.refresh_preview)

    def refresh_preview(self):
        self.preview_job = None
        if self.busy:
            return
        try:
            area, pitch, dwell = self.read_params()
            self.plan = plan_scan(self.cal, area, pitch, serpentine=self.serp.get())
        except ValueError as e:
            self.plan = None
            self.v_plan.set(str(e))
            self.l_plan.configure(fg=C["bad"])
        else:
            p = self.plan
            sx = (p.xs[-1] - p.xs[0]) / max(1, p.ncols - 1)
            sy = (p.ys[-1] - p.ys[0]) / max(1, p.nrows - 1)
            self.v_plan.set(f"{p.ncols} x {p.nrows} = {len(p.points)} points | step {sx:.2f} x {sy:.2f} mm\n"
                            f"about {mmss(len(p.points) * dwell)}" + "".join(f"\n! {n}" for n in p.notes))
            self.l_plan.configure(fg=C["warn"] if p.notes else C["text"])
        self.rebuild_plan_items()
        self.show_area()
        self.buttons()

    def buttons(self):
        run, pause = self.scanning, self.scan and self.scan.state == "paused"
        self.enable(self.b_cal, not self.busy and not self.demo)
        self.enable(self.b_start, not run and bool(self.plan))
        self.enable(self.b_pause, run)
        self.b_pause.configure(text="Resume" if pause else "Pause")
        self.enable(self.b_stop, run)

    def start_scan(self):
        self.refresh_preview()
        if self.busy or not self.plan:
            return
        if self.laser.get() and not messagebox.askokcancel(
                "Laser is ON", "The beam will stop at every point of the scan for the dwell time.\n"
                "Eyewear on, beam stop in place?\n\nStart the scan with the laser ON?", parent=self.root):
            return
        _, pitch, dwell = self.read_params()
        self.scan = RasterScan(self.plan, dwell)
        meta = (f"area {self.plan.area} mm, pitch {pitch:g} mm, dwell {dwell * 1000:g} ms, {self.cal.kind} mode={self.cal.mode}, "
                f"laser={'on' if self.laser.get() else 'off'}")
        self.rec = ScanRecorder(meta, (self.cal.meta or {}).get("name", ""))
        self.run.info(f"scan start: {len(self.plan.points)} points, {meta}, file {self.rec.path.name}")
        for n in self.plan.notes:
            self.run.warn(f"scan: {n}")
        self.rebuild_plan_items()
        self.scan.start(time.monotonic())
        self.t_scan0 = time.monotonic()
        self.sent = None
        self.say("Scan running. Space = pause, Esc = stop and laser off.", "accent")
        self.buttons()

    def toggle_pause(self):
        if not self.scanning:
            return
        now = time.monotonic()
        if self.scan.state == "running":
            self.scan.pause(now)
            self.run.info("scan paused")
        else:
            self.scan.resume(now)
            self.run.info("scan resumed")
        self.buttons()

    def stop_scan(self):
        if self.scanning:
            self.scan.abort(time.monotonic())
            self.finish(f"scan aborted at point {self.scan.i + 1}/{self.scan.n}", "warn")

    def finish(self, text, kind):
        self.laser.set(False)                                      # every end of a scan: laser off, spot stays
        self.on_laser()
        if self.rec:
            self.rec.close()
            text += f". Saved {self.rec.path.relative_to(self.rec.path.parents[2]).as_posix()}"
        self.run.info(text)
        self.target = self.pos or self.target
        self.sent = (*self.target, False)
        self.say(text, kind)
        self.buttons()

    # ---------------------------------------------------------------- loops
    def move(self, X, Y):
        """Send one calibrated move. The spot is only updated after the Nano answered ok."""
        cx, cy = self.cal.to_dac(X, Y)
        t = time.perf_counter()
        self.g.goto(cx, cy, laser=self.laser.get())
        self.latency = (time.perf_counter() - t) * 1000
        self.cmd_times.append(time.monotonic())
        self.codes, self.pos = (Galvo.clip(cx), Galvo.clip(cy)), (X, Y)
        self.trail.append((time.monotonic(), X, Y))
        return cx, cy

    def tick(self):
        now = time.monotonic()
        if self.scan and self.scan.state == "running":
            ev = self.scan.poll(now)
            if ev and ev[0] == "move":
                row, col, X, Y = ev[1]
                cx, cy = self.move(X, Y)
                self.rec.add(self.scan.i, row, col, now - self.t_scan0, X, Y, cx, cy, self.laser.get())
                if self.scan.i < len(self.plan_items):
                    self.cv.itemconfigure(self.plan_items[self.scan.i], fill=C["seen"])
            elif ev:
                self.finish(f"Scan done: {self.scan.n} points in {mmss(self.scan.elapsed(now))}", "ok")
        elif not self.busy:
            want = (*self.target, self.laser.get())
            if want != self.sent:
                self.sent = want
                X, Y, _ = want
                if self.cal.reachable(X, Y):
                    self.move(X, Y)
                    self.say("" if self.cal.inside(X, Y) else "Outside the calibrated square: less accurate", "warn")
                else:
                    self.say(f"({X:.2f}, {Y:.2f}) is not reachable: beam not moved", "bad")
        self.root.after(5, self.tick)

    def beat(self):
        """Ask the Nano where it is (a few times a second) and compare with what we commanded."""
        if self.codes:
            m = re.search(r"x=(\d+) y=(\d+)", self.g.status())
            if m:
                nx, ny = int(m.group(1)), int(m.group(2))
                self.sync = max(abs(nx - self.codes[0]), abs(ny - self.codes[1])) <= 1
                self.v_sync.set("Nano readback matches the command" if self.sync else
                                f"MISMATCH: Nano holds x {nx} y {ny}")
                self.l_sync.configure(fg=C["ok"] if self.sync else C["bad"])
        self.root.after(500, self.beat)

    def render(self):
        now = time.monotonic()
        cv, hf = self.cv, self.half
        if hasattr(self, "k") and self.pos:
            X, Y = self.pos
            sx, sy = self.px(X, Y)
            r = self.spot_r.get()
            col = C["bad"] if self.laser.get() else C["accent"]
            cv.coords(self.core, sx - r, sy - r, sx + r, sy + r)
            cv.itemconfigure(self.core, fill=mix(col, "#ffffff", 0.7), state="normal")
            cv.coords(self.halo, sx - r - 3, sy - r - 3, sx + r + 3, sy + r + 3)
            cv.itemconfigure(self.halo, outline=mix(C["canvas"], col, 0.55), state="normal")
            x0, y0, x1, y1 = self.px(-hf, hf) + self.px(hf, -hf)
            cv.coords(self.ch[0], x0, sy, x1, sy)
            cv.coords(self.ch[1], sx, y0, sx, y1)
            cv.coords(self.mark[0], sx - 4, y1 + 1, sx + 4, y1 + 1, sx, y1 - 6)
            cv.coords(self.mark[1], x0 - 1, sy - 4, x0 - 1, sy + 4, x0 + 6, sy)
            cv.itemconfigure(self.mark[0], fill=col)
            cv.itemconfigure(self.mark[1], fill=col)
            T = self.trail_s.get()
            while self.trail and now - self.trail[0][0] > T:
                self.trail.popleft()
            pts = list(self.trail)[-(TRAIL_ITEMS + 1):]
            for j, item in enumerate(self.trail_items):
                f = max(0.0, 1 - (now - pts[j + 1][0]) / T) if T > 0 and j + 1 < len(pts) else 0
                if f < 0.03:
                    cv.itemconfigure(item, state="hidden")
                    continue
                cv.coords(item, *self.px(*pts[j][1:]), *self.px(*pts[j + 1][1:]))
                cv.itemconfigure(item, state="normal", fill=mix(C["canvas"], col, 0.15 + 0.85 * f), width=1 + 1.5 * f)
            self.v_x.set(f"{X:+.2f}")
            self.v_y.set(f"{Y:+.2f}")
            self.v_codes.set(f"DAC codes   x {self.codes[0]:4d}   y {self.codes[1]:4d}")
            if now - self.last_hist > 0.033:
                self.last_hist = now
                self.hist.append((now, X, Y))
        while self.cmd_times and now - self.cmd_times[0] > 1:
            self.cmd_times.popleft()
        self.v_link.set(f"link {len(self.cmd_times):3d} cmd/s | last {self.latency:4.1f} ms" + ("  | DEMO" if self.demo else ""))
        self.status_panel(now)
        self.draw_chart(now)
        self.root.after(16, self.render)

    def status_panel(self, now):
        sc = self.scan
        if self.calib:
            name, fg = "CALIBRATING", C["warn"]
        elif sc and sc.state in ("running", "paused"):
            n = sc.n
            self.bar["value"] = 100 * (sc.i + 1) / n
            row = sc.current[0] + 1 if sc.current else 0
            self.v_prog.set(f"point {sc.i + 1}/{n} | row {row}/{self.plan.nrows}\n"
                            f"elapsed {mmss(sc.elapsed(now))} | left {mmss(sc.eta(now))}")
            name, fg = ("PAUSED", C["warn"]) if sc.state == "paused" else ("SCANNING", C["accent"])
        elif sc and sc.state == "done":
            self.bar["value"] = 100
            name, fg = "DONE", C["ok"]
        elif sc and sc.state == "aborted":
            name, fg = "STOPPED", C["bad"]
        else:
            name, fg = ("MOVING", C["accent"]) if self.cmd_times else ("IDLE", C["dim"])
        self.pill.configure(text=name, fg=fg, bg=mix(C["bg"], fg, 0.18))

    def draw_chart(self, now):
        w, h = self.chart.winfo_width(), self.chart.winfo_height()
        while self.hist and now - self.hist[0][0] > HIST_S:
            self.hist.popleft()
        if len(self.hist) < 2 or w < 20:
            return
        for item, idx in ((self.ch_x, 1), (self.ch_y, 2)):
            xy = []
            for p in self.hist:
                xy += [w - (now - p[0]) / HIST_S * w, h / 2 - p[idx] / self.half * (h / 2 - 4)]
            self.chart.coords(item, *xy)

    def say(self, text, kind="dim"):
        self.v_msg.set(text)
        self.l_msg.configure(fg=C.get(kind, C["dim"]))

    def shutdown(self):
        if self.rec:
            self.rec.close()


def main():
    ap = argparse.ArgumentParser(description="Galvo dashboard: pointer + calibrated raster scan")
    ap.add_argument("port", help="serial port, or 'demo' to preview without hardware")
    ap.add_argument("--name", default="", help="calibration set-up name")
    ap.add_argument("--range", type=float, help="half side of the grid in mm (default: calibrated square)")
    ap.add_argument("--laser", action="store_true", help="enable the Laser tick box")
    a = ap.parse_args()
    if a.range is not None and not a.range > 0:
        ap.error("--range must be positive")
    demo = a.port == "demo"
    a.action, a.args = "gui", []
    run = _NoLog() if demo else RunLog(a)
    status, g, app = "ok", None, None
    try:
        g = DemoGalvo() if demo else Galvo(a.port, log=run)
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
        root.protocol("WM_DELETE_WINDOW", root.quit)
        signal.signal(signal.SIGINT, lambda *_: root.quit())
        app = App(root, g, cal, half, a.laser, run, demo)
        root.mainloop()
        if failed:
            raise failed[0]
    except Exception as e:
        status = "error"
        run.error(f"{type(e).__name__}: {e}")
        raise
    finally:
        try:
            if app:
                app.shutdown()
            if g:
                g.close()                 # H: laser off, mirrors to centre
        finally:
            run.finish(status)


if __name__ == "__main__":
    main()
