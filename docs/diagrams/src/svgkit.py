"""Tiny SVG builder with an overlap checker (monospace text, so widths are exact)."""
from xml.sax.saxutils import escape

CW = 0.6021          # DejaVu Sans Mono advance width per em
ASC, DESC = 0.76, 0.24
INK = "#1f2328"
MUTED = "#57606a"
OK = "#1a7f37"       # datasheet / clearly seen
AMBER = "#9a5b00"    # seller label / assumed
RED = "#c62828"      # unknown - measure first
FONT = "'DejaVu Sans Mono','Liberation Mono',Menlo,Consolas,monospace"


class Fig:
    def __init__(self, w, h, title):
        self.w, self.h, self.title = w, h, title
        self.out = []
        self.rects = []   # (x0,y0,x1,y1,name)
        self.texts = []   # (x0,y0,x1,y1,str)
        self.segs = []    # (x1,y1,x2,y2)

    # ---------- primitives ----------
    def R(self, x, y, w, h, fill="none", stroke=INK, sw=1.4, dash=None, rx=3, name="", check=True, op=1):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        o = f' opacity="{op}"' if op != 1 else ""
        self.out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
                        f'stroke="{stroke}" stroke-width="{sw}"{d}{o}/>')
        if check:
            self.rects.append((x, y, x + w, y + h, name or f"rect@{x},{y}"))

    def C(self, cx, cy, r, fill="none", stroke=INK, sw=1.4, dash=None, check=True, name=""):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.out.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')
        if check:
            self.rects.append((cx - r, cy - r, cx + r, cy + r, name or f"circle@{cx},{cy}"))

    def L(self, x1, y1, x2, y2, stroke=INK, sw=1.4, dash=None, check=True):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.out.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{stroke}" stroke-width="{sw}"{d} stroke-linecap="round"/>')
        if check:
            self.segs.append((x1, y1, x2, y2))

    def P(self, d, fill="none", stroke=INK, sw=1.4):
        self.out.append(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def T(self, x, y, s, size=12, anchor="start", fill=INK, weight="normal", check=True):
        w = len(s) * size * CW
        x0 = {"start": x, "middle": x - w / 2, "end": x - w}[anchor]
        wt = ' font-weight="bold"' if weight == "bold" else ""
        self.out.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{fill}"{wt}>{escape(s).replace("  ", "&#160; ").replace("&#160;  ", "&#160;&#160; ").replace(" ", "&#160;") if "  " in s or s.startswith(" ") else escape(s)}</text>')
        if check:
            self.texts.append((x0, y - ASC * size, x0 + w, y + DESC * size, s))
        return x0 + w

    def lines(self, x, y, rows, size=12, lh=None, **kw):
        lh = lh or round(size * 1.5)
        for r in rows:
            if isinstance(r, tuple):
                s, col = r[0], r[1]
                wt = r[2] if len(r) > 2 else "normal"
                self.T(x, y, s, size, fill=col, weight=wt, **kw)
            elif r:
                self.T(x, y, r, size, **kw)
            y += lh
        return y

    # ---------- checks ----------
    def check(self):
        P = 1.0
        probs = []
        def inter(a, b, pad=0.0):
            return min(a[2], b[2]) - max(a[0], b[0]) > pad and min(a[3], b[3]) - max(a[1], b[1]) > pad
        def contains(o, i):
            return o[0] <= i[0] + 0.01 and o[1] <= i[1] + 0.01 and o[2] >= i[2] - 0.01 and o[3] >= i[3] - 0.01
        T = self.texts
        for i in range(len(T)):
            a = T[i]
            if a[0] < 2 or a[1] < 2 or a[2] > self.w - 2 or a[3] > self.h - 2:
                probs.append(f"text off canvas: {a[4]!r}")
            for j in range(i + 1, len(T)):
                if inter(a, T[j], -P):   # require >= 1px clearance
                    probs.append(f"text/text: {a[4]!r} x {T[j][4]!r}")
            for r in self.rects:
                if inter(a, r) and not contains(r, a):
                    probs.append(f"text crosses box edge: {a[4]!r} x {r[4]}")
            for s in self.segs:
                if seg_hits_box(s, (a[0] - P, a[1] - P, a[2] + P, a[3] + P)):
                    probs.append(f"line through text: {a[4]!r} x seg{tuple(round(v) for v in s)}")
        R = self.rects
        for i in range(len(R)):
            for j in range(i + 1, len(R)):
                a, b = R[i], R[j]
                if inter(a, b, 0.01) and not contains(a, b) and not contains(b, a):
                    probs.append(f"box/box partial overlap: {a[4]} x {b[4]}")
        return probs

    def save(self, path, desc=""):
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}" font-family="{FONT}" xml:space="preserve" style="white-space:pre">\n'
                f'<title>{escape(self.title)}</title>\n<desc>{escape(desc)}</desc>\n'
                f'<rect x="0" y="0" width="{self.w}" height="{self.h}" fill="#ffffff"/>\n')
        with open(path, "w") as f:
            f.write(head + "\n".join(self.out) + "\n</svg>\n")


def seg_hits_box(s, b):
    """Liang-Barsky clip: does segment s intersect box b (x0,y0,x1,y1)?"""
    x1, y1, x2, y2 = s
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - b[0]), (dx, b[2] - x1), (-dy, y1 - b[1]), (dy, b[3] - y1)):
        if p == 0:
            if q < 0:
                return False
        else:
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 > t1:
                return False
    return True


# ---------- composite helpers ----------
def ic(f, x, y, pins, title, sub, status=OK, pitch=26, bw=120, stub=14, size=12, centre=""):
    """DIP/SOIC block. pins: list of (name, colour) in pin-number order 1..n."""
    n = len(pins)
    half = n // 2
    h = pitch * half + 20
    dash = None if status == OK else "6 4"
    col = status
    f.R(x, y, bw, h, fill="#fafbfc", stroke=col, sw=1.8, dash=dash, name=title)
    f.P(f"M {x + bw/2 - 10} {y} A 10 10 0 0 0 {x + bw/2 + 10} {y}", stroke=col)   # notch
    f.T(x + bw / 2, y - 30, title, 13, "middle", weight="bold")
    if sub:
        f.T(x + bw / 2, y - 12, sub, 11, "middle", fill=col)
    for i in range(half):
        yy = y + 10 + pitch * (i + 0.5)
        # left: pin i+1
        f.R(x - stub, yy - 4, stub, 8, fill="#c9ced6", stroke="#8c959f", sw=1, rx=1, name=f"pinL{i}")
        f.T(x + 6, yy + 4, str(i + 1), 11, fill=MUTED)
        nm, c = pins[i]
        f.T(x - stub - 6, yy + 4, nm, size, "end", fill=c)
        # right: pin n-i
        f.R(x + bw, yy - 4, stub, 8, fill="#c9ced6", stroke="#8c959f", sw=1, rx=1, name=f"pinR{i}")
        f.T(x + bw - 6, yy + 4, str(n - i), 11, "end", fill=MUTED)
        nm, c = pins[n - 1 - i]
        f.T(x + bw + stub + 6, yy + 4, nm, size, fill=c)
    if centre:
        f.T(x + bw / 2, y + h / 2 + 4, centre, 11, "middle", fill=MUTED)
    f.C(x + 22, y + 12, 3, fill=col, stroke=col, check=False)   # pin-1 dot
    return y + h


def legend(f, x, y, items=None):
    items = items or [(OK, "seen clearly in the photos, measured, or datasheet"),
                      (AMBER, "seller's label or our assumption - verify with a meter"),
                      (RED, "unknown - measure before relying on it")]
    f.T(x, y, "Legend", 12, weight="bold")
    y += 20
    for col, s in items:
        f.R(x, y - 10, 14, 12, fill=col, stroke=col, rx=2, name=f"sw{y}")
        f.T(x + 22, y, s, 11)
        y += 18
    f.R(x, y - 10, 14, 12, fill="none", stroke=INK, dash="4 3", rx=2, name=f"sw{y}")
    f.T(x + 22, y, "dashed outline = part identity not verified", 11)
    return y + 18
