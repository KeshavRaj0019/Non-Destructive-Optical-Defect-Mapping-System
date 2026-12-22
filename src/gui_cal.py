#!/usr/bin/env python3
"""Plane calibration inside the dashboard (the GUI version of 'galvo.py <port> calibrate').

gui.py calls ask_params() when you press Calibrate, then CalSession walks through the marks: the canvas shows
the marks (done = green, current = highlighted), you jog the real laser spot onto each physical mark and
press Record. At the end you see the fit table, choose Save, and the dashboard switches to the new calibration.
"""
import io
import math
import re
import time
import tkinter as tk
from tkinter import messagebox, ttk

from galvo import CAL_WARN_FRACTION, CENTER, PROJECT_ROOT, Galvo, cal_files, choose_model, predict_codes
from plane_cal import MODELS, grid_points, report, save_points

MIN_MARKS = 6
MOVES = {"up": (0, 1), "w": (0, 1), "down": (0, -1), "s": (0, -1),
         "left": (-1, 0), "a": (-1, 0), "right": (1, 0), "d": (1, 0)}


def rel(p):
    try:
        return p.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(p)


def modal(app, C, title):
    top = tk.Toplevel(app.root)
    top.title(title)
    top.configure(bg=C["card"])
    top.transient(app.root)
    return top


def ask_params(app, C):
    """Parameter dialog. Returns dict(grid, side, name, model) or None."""
    top = modal(app, C, "Calibrate")
    meta = app.cal.meta or {}
    v = dict(grid=tk.StringVar(value=str(meta.get("grid", 3))), side=tk.StringVar(value=f"{meta.get('side_mm', 20):g}"),
             name=tk.StringVar(value=meta.get("name", "")), model=tk.StringVar(value="auto"))
    lab = dict(bg=C["card"], fg=C["dim"], font=app.f_txt, anchor="w")
    for r, (text, key) in enumerate((("Marks per side (3-7)", "grid"), ("Side of the square (mm)", "side"),
                                     ("Set-up name (file suffix)", "name"))):
        tk.Label(top, text=text, **lab).grid(row=r, column=0, sticky="w", padx=(14, 8), pady=(10 if r == 0 else 3, 3))
        tk.Entry(top, textvariable=v[key], width=14, bg=C["field"], fg=C["text"], insertbackground=C["text"],
                 relief="flat", highlightthickness=1, highlightbackground=C["line"], highlightcolor=C["accent"],
                 font=app.f_mono).grid(row=r, column=1, padx=(0, 14), pady=(10 if r == 0 else 3, 3))
    tk.Label(top, text="Model", **lab).grid(row=3, column=0, sticky="w", padx=(14, 8), pady=3)
    om = tk.OptionMenu(top, v["model"], "auto", *MODELS)
    om.configure(bg=C["field"], fg=C["text"], activebackground=C["line"], activeforeground=C["text"],
                 relief="flat", highlightthickness=0, font=app.f_mono)
    om.grid(row=3, column=1, sticky="ew", padx=(0, 14), pady=3)
    info = tk.Label(top, bg=C["card"], font=app.f_mono, wraplength=330, justify="left", anchor="w")
    info.grid(row=4, column=0, columnspan=2, sticky="w", padx=14, pady=(6, 2))
    msg = tk.Label(top, text="", bg=C["card"], fg=C["bad"], font=app.f_txt, wraplength=330, justify="left")
    msg.grid(row=5, column=0, columnspan=2, sticky="w", padx=14)
    out = {}

    def refresh(*_):
        path = cal_files(app.g.mode, v["name"].get().strip())[0]
        info.configure(text=("REPLACES " if path.exists() else "Creates ") + rel(path),
                       fg=C["warn"] if path.exists() else C["dim"])

    def go(_=None):
        try:
            n, side = int(v["grid"].get()), float(v["side"].get().replace(",", "."))
        except ValueError:
            return msg.configure(text="Marks per side and the side must be numbers")
        name = v["name"].get().strip()
        if not (3 <= n <= 7 and 0 < side <= 300):
            return msg.configure(text="Marks per side: 3 to 7. Side: above 0 and up to 300 mm")
        if not re.fullmatch(r"[A-Za-z0-9_-]*", name):
            return msg.configure(text="Name: letters, digits, - and _ only")
        out.update(grid=n, side=side, name=name, model=v["model"].get())
        top.destroy()

    v["name"].trace_add("write", refresh)
    refresh()
    row = tk.Frame(top, bg=C["card"])
    row.grid(row=6, column=0, columnspan=2, sticky="ew", padx=14, pady=12)
    app.button(row, "Start", go, "primary").pack(side="left", expand=True, fill="x", padx=2)
    app.button(row, "Cancel", top.destroy, "ghost").pack(side="left", expand=True, fill="x", padx=2)
    top.bind("<Return>", go)
    top.bind("<Escape>", lambda e: top.destroy())
    top.grab_set()
    app.root.wait_window(top)
    return out or None


class CalSession:
    def __init__(self, app, C, p):
        self.app, self.C, self.p = app, C, p
        self.marks = grid_points(p["grid"], p["side"])
        self.total = len(self.marks)
        self.codes, self.step, self.x, self.y, self.keyid = [], 64, CENTER, CENTER, None
        self.cal_path, self.points_path = cal_files(app.g.mode, p["name"])

    # ------------------------------------------------------------ start / end
    def begin(self):
        a, C = self.app, self.C
        a.calib, self.saved_half = self, a.half
        a.half = max(a.half, math.ceil(self.p["side"] / 2 * 1.12))     # the whole square of marks must fit on the grid
        a.plan, self.pos_was = None, a.pos
        a.pos = None
        a.trail.clear()
        a.v_x.set("--")
        a.v_y.set("--")
        a.rebuild_plan_items()
        a.show_area()
        a.raster_card.pack_forget()
        body = a.card(a.side, "Calibration")
        self.card = body.master
        self.card.pack(fill="x", pady=(0, 8), before=a.manual_card)
        self.v_mark, self.v_target, self.v_state = tk.StringVar(), tk.StringVar(), tk.StringVar()
        tk.Label(body, textvariable=self.v_mark, bg=C["card"], fg=C["accent"], font=(a.mono, 14, "bold")).pack(anchor="w")
        tk.Label(body, textvariable=self.v_target, bg=C["card"], fg=C["text"], font=a.f_mono).pack(anchor="w")
        tk.Label(body, textvariable=self.v_state, bg=C["card"], fg=C["dim"], font=a.f_mono).pack(anchor="w")
        pad = tk.Frame(body, bg=C["card"])
        pad.pack(fill="x", pady=6)
        for txt, dx, dy in (("<", -1, 0), ("v", 0, -1), ("^", 0, 1), (">", 1, 0)):
            a.button(pad, txt, lambda dx=dx, dy=dy: self.jog(dx, dy), "ghost").pack(side="left", expand=True, fill="x", padx=2)
        a.button(pad, "Step -", lambda: self.set_step(self.step // 2), "ghost").pack(side="left", padx=(10, 2))
        a.button(pad, "+", lambda: self.set_step(self.step * 2), "ghost").pack(side="left", padx=2)
        r1, r2 = tk.Frame(body, bg=C["card"]), tk.Frame(body, bg=C["card"])
        r1.pack(fill="x")
        r2.pack(fill="x", pady=(4, 0))
        self.b_rec = a.button(r1, "Record mark", self.record, "primary")
        self.b_back = a.button(r1, "Back", self.back, "ghost")
        self.b_fin = a.button(r2, "Finish", self.finish, "ghost")
        for b in (self.b_rec, self.b_back, self.b_fin, a.button(r2, "Abort", self.abort, "danger")):
            b.pack(side="left", expand=True, fill="x", padx=2)
        self.bar = ttk.Progressbar(body, style="D.Horizontal.TProgressbar", maximum=self.total)
        self.bar.pack(fill="x", pady=(8, 4))
        hint = ("Jog the real laser spot onto the physical mark, then Record. Arrows/WASD move, +/- change the step, "
                "Enter records, B goes back. Tick Laser to see the spot; Esc switches it off.")
        if a.g.mode == "direct":
            hint += " Direct mode: aim so the whole square lies on the reachable side."
        tk.Label(body, text=hint, bg=C["card"], fg=C["dim"], font=a.f_txt, wraplength=315, justify="left").pack(anchor="w")
        self.keyid = a.root.bind("<Key>", self.key, add="+")
        a.run.info(f"calibration started: {self.p['grid']}x{self.p['grid']} marks, side {self.p['side']:g} mm, "
                   f"model {self.p['model']}, file {rel(self.cal_path)}")
        a.layout()
        a.buttons()
        a.cv.focus_set()
        a.say("Calibration: the old one stays in use until you save.", "warn")
        self.go()

    def end(self):
        a = self.app
        if self.keyid:
            a.root.unbind("<Key>", self.keyid)
        self.card.destroy()
        a.calib = None
        a.raster_card.pack(fill="x", pady=(0, 8), before=a.manual_card)
        a.half = self.saved_half
        a.cv.delete("calui")
        a.codes, a.target, a.sent = None, (0.0, 0.0), None
        a.layout()
        a.refresh_preview()
        a.cv.focus_set()

    # ------------------------------------------------------------ jogging and marks
    def key(self, e):
        if isinstance(self.app.root.focus_get(), tk.Entry):
            return
        k = e.keysym.lower()
        if k in MOVES:
            self.jog(*MOVES[k])
        elif k in ("plus", "equal", "kp_add"):
            self.set_step(self.step * 2)
        elif k in ("minus", "kp_subtract"):
            self.set_step(self.step // 2)
        elif k in ("return", "kp_enter", "r"):
            self.record()
        elif k in ("backspace", "b"):
            self.back()

    def set_step(self, s):
        self.step = max(1, min(512, s))
        self.refresh()

    def jog(self, dx, dy):
        if len(self.codes) < self.total:
            self.x, self.y = Galvo.clip(self.x + dx * self.step), Galvo.clip(self.y + dy * self.step)
            self.go()

    def go(self):
        a = self.app
        a.g.goto(self.x, self.y, laser=a.laser.get())
        a.codes = (self.x, self.y)
        a.cmd_times.append(time.monotonic())
        self.refresh()

    resend = go

    def record(self):
        n = len(self.codes)
        if n >= self.total:
            return
        X, Y = self.marks[n]
        self.codes.append((self.x, self.y))
        self.app.run.info(f"cal mark {n + 1}/{self.total}: code ({self.x}, {self.y}) = ({X:+.2f}, {Y:+.2f}) mm")
        if len(self.codes) == self.total:
            self.refresh()
            return self.finish()
        self.x, self.y = (Galvo.clip(v) for v in predict_codes(self.marks, self.codes, self.marks[len(self.codes)]))
        self.go()

    def back(self):
        if not self.codes:
            return self.app.say("Nothing recorded yet", "warn")
        self.x, self.y = self.codes.pop()
        self.app.run.info(f"cal: back to mark {len(self.codes) + 1}")
        self.go()

    # ------------------------------------------------------------ display
    def refresh(self):
        a, n = self.app, len(self.codes)
        if n < self.total:
            X, Y = self.marks[n]
            self.v_mark.set(f"Mark {n + 1} / {self.total}")
            self.v_target.set(f"target  X {X:+.1f}   Y {Y:+.1f} mm")
        else:
            self.v_mark.set("All marks recorded")
            self.v_target.set("")
        self.v_state.set(f"DAC x {self.x:4d} y {self.y:4d} | step {self.step}")
        a.v_codes.set(f"DAC codes   x {self.x:4d}   y {self.y:4d}")
        self.bar["value"] = n
        a.enable(self.b_rec, n < self.total)
        a.enable(self.b_back, n > 0)
        a.enable(self.b_fin, n >= MIN_MARKS)
        self.draw_cal()

    def draw_cal(self):
        a, cv, C = self.app, self.app.cv, self.C
        if not hasattr(a, "k"):
            return
        cv.delete("calui")
        n, hf = len(self.codes), a.half
        for i, (X, Y) in enumerate(self.marks):
            x, y = a.px(X, Y)
            if i < n:
                cv.create_oval(x - 8, y - 8, x + 8, y + 8, fill=C["ok"], outline="", tags="calui")
                cv.create_text(x, y, text=str(i + 1), fill="#04110f", font=(a.mono, 8, "bold"), tags="calui")
            elif i == n:
                cv.create_line(*a.px(-hf, Y), *a.px(hf, Y), fill=C["accent"], dash=(3, 5), tags="calui")
                cv.create_line(*a.px(X, -hf), *a.px(X, hf), fill=C["accent"], dash=(3, 5), tags="calui")
                cv.create_oval(x - 12, y - 12, x + 12, y + 12, outline=C["accent"], width=3, tags="calui")
                cv.create_text(x, y, text=str(i + 1), fill=C["accent"], font=(a.mono, 9, "bold"), tags="calui")
                cv.create_text(x - 16 if X > 0 else x + 16, y - 14, text=f"({X:+.1f}, {Y:+.1f})", fill=C["accent"],
                               anchor="e" if X > 0 else "w", font=(a.mono, 8), tags="calui")
            else:
                cv.create_oval(x - 7, y - 7, x + 7, y + 7, outline=C["dim"], tags="calui")
                cv.create_text(x, y, text=str(i + 1), fill=C["dim"], font=(a.mono, 8), tags="calui")

    # ------------------------------------------------------------ finishing
    def abort(self):
        a = self.app
        if self.codes and not messagebox.askokcancel(
                "Abort calibration", f"Discard the {len(self.codes)} marks recorded?\nNothing is saved.", parent=a.root):
            return
        a.run.warn("calibration aborted by the user")
        self.leave("Calibration aborted: nothing saved, the previous calibration is still in use.", "warn")

    def leave(self, text, kind):
        a = self.app
        a.laser.set(False)
        a.on_laser()
        self.end()
        self.later(text, kind)

    def later(self, text, kind):
        """Say it after the first move to the new centre, which would otherwise clear the message."""
        self.app.root.after(100, lambda: self.app.say(text, kind))

    def finish(self):
        a, p = self.app, self.p
        a.laser.set(False)
        a.on_laser()
        n = len(self.codes)
        if n < MIN_MARKS:
            return a.say(f"Need at least {MIN_MARKS} marks, have {n}", "warn")
        world, buf = self.marks[:n], io.StringIO()
        cals = report(world, self.codes, a.g.mode, out=buf)
        try:
            if not cals:
                raise SystemExit("No model could be fitted to these marks.")
            kind = choose_model(p["model"], cals)
        except SystemExit as e:
            return messagebox.showerror("Calibration", f"{e}\nUse Back to correct a mark.\n\n{buf.getvalue()}", parent=a.root)
        cal, s = cals[kind], cals[kind].stats
        loo = "n/a" if s["loo_rms_mm"] is None else f"{s['loo_rms_mm']:.3f} mm"
        warn = s["rms_mm"] > CAL_WARN_FRACTION * p["side"]
        head = f"Model {kind}: fit {s['rms_mm']:.3f} mm rms, worst {s['max_mm']:.3f} mm, leave-one-out {loo}"
        choice = self.review(head, buf.getvalue(), warn)
        if choice == "back":
            return a.say("Back to the marks: use Back to correct one, Finish when ready.", "warn")
        if choice == "discard":
            return self.leave("Calibration discarded: the previous calibration is still in use.", "warn")
        cal.meta.update({"grid": p["grid"], "side_mm": p["side"], "name": p["name"],
                         "created": time.strftime("%Y-%m-%d %H:%M:%S"), "points_file": rel(self.points_path)})
        save_points(self.points_path, world, self.codes, a.g.mode, f"grid={p['grid']}x{p['grid']} side_mm={p['side']:g} name={p['name'] or '-'}")
        cal.save(self.cal_path)
        a.run.info(f"cal saved: model {kind}, {n} marks, rms {s['rms_mm']:.3f} mm, loo {loo}, mode {a.g.mode}, "
                   f"side {p['side']:g} mm, file {rel(self.cal_path)}")
        if warn:
            a.run.warn(f"calibration fit error {s['rms_mm']:.2f} mm is above {CAL_WARN_FRACTION:.0%} of the square")
        self.end()
        a.apply_calibration(cal)
        self.later(f"Saved {rel(self.cal_path)} ({kind}, fit {s['rms_mm']:.2f} mm rms) and now using it."
                   + (f" Next time start with --name {p['name']}." if p["name"] else ""), "ok")

    def review(self, head, table, warn):
        a, C = self.app, self.C
        top = modal(a, C, "Calibration result")
        res = {"v": "back"}
        tk.Label(top, text=head, bg=C["card"], fg=C["warn"] if warn else C["ok"], font=(a.mono, 10, "bold"),
                 anchor="w").pack(fill="x", padx=12, pady=(10, 2))
        note = ("Fit error is high: check the marks flagged below (spot not on the mark, or a wrong key).\n" if warn else "")
        note += ("Saving REPLACES " if self.cal_path.exists() else "Saving creates ") + rel(self.cal_path)
        tk.Label(top, text=note, bg=C["card"], fg=C["dim"], font=a.f_txt, justify="left", anchor="w").pack(fill="x", padx=12)
        t = tk.Text(top, width=84, height=22, bg=C["field"], fg=C["text"], font=a.f_mono, relief="flat", wrap="none")
        t.insert("1.0", table)
        t.configure(state="disabled")
        t.pack(padx=12, pady=8)
        row = tk.Frame(top, bg=C["card"])
        row.pack(fill="x", padx=10, pady=(0, 10))

        def pick(v):
            res["v"] = v
            top.destroy()

        for text, v, kind in (("Save and use", "save", "primary"), ("Back to marks", "back", "ghost"), ("Discard", "discard", "danger")):
            a.button(row, text, lambda v=v: pick(v), kind).pack(side="left", expand=True, fill="x", padx=2)
        top.protocol("WM_DELETE_WINDOW", lambda: pick("back"))
        top.grab_set()
        a.root.wait_window(top)
        return res["v"]
