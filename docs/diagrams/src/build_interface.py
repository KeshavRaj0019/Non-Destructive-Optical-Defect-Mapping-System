"""Interface board connection diagrams: direct mode (no TL084) and with the TL084.
Usage: python3 build_interface.py [out_dir]   (default: docs/diagrams)"""
import sys
from pathlib import Path
from svgkit import Fig, INK, MUTED, OK, AMBER, RED

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
OUT.mkdir(parents=True, exist_ok=True)
results = {}
WIRE = "#1f2328"
EXT_FILL, EXT_LINE = "#eef1f4", "#8c959f"
BOARD = "#1b5fb8"


def done(f, name, desc):
    f.save(OUT / name, desc)
    results[name] = f.check()


# ---------------- symbols ----------------
def wire(f, pts, col=WIRE, sw=1.6):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        f.L(x1, y1, x2, y2, stroke=col, sw=sw)


def dot(f, x, y):
    f.C(x, y, 3.5, fill=WIRE, stroke=WIRE, check=False)


def flag(f, x, y, text, col=OK):
    """Net label box centred on (x, y)."""
    w = len(text) * 11 * 0.6021 + 12
    f.R(x - w / 2, y - 10, w, 20, fill="#ffffff", stroke=col, sw=1.4, rx=9, name=f"flag{text}{x},{y}")
    f.T(x, y + 4, text, 11, "middle", fill=col, weight="bold")


def gnd(f, x, y):
    """Ground symbol hanging below (x, y)."""
    f.L(x, y, x, y + 10, stroke=WIRE, sw=1.6)
    for k, hw in enumerate((10, 6, 2)):
        f.L(x - hw, y + 10 + 5 * k, x + hw, y + 10 + 5 * k, stroke=WIRE, sw=1.6)


def res_h(f, x1, x2, y, label):
    f.R(x1, y - 7, x2 - x1, 14, fill="#ffffff", stroke=WIRE, sw=1.6, rx=1, name=f"rh{x1},{y}")
    f.T((x1 + x2) / 2, y - 12, label, 11, "middle", fill=INK)


def res_v(f, x, y1, y2, label, side="R"):
    f.R(x - 7, y1, 14, y2 - y1, fill="#ffffff", stroke=WIRE, sw=1.6, rx=1, name=f"rv{x},{y1}")
    if side == "R":
        f.T(x + 13, (y1 + y2) / 2 + 4, label, 11, fill=INK)
    else:
        f.T(x - 13, (y1 + y2) / 2 + 4, label, 11, "end", fill=INK)


def cap_v(f, x, y, label, side="R"):
    """Capacitor plates at y and y+6 on a vertical wire through x."""
    f.L(x - 10, y, x + 10, y, stroke=WIRE, sw=2.2)
    f.L(x - 10, y + 6, x + 10, y + 6, stroke=WIRE, sw=2.2)
    if side == "R":
        f.T(x + 15, y + 7, label, 11, fill=INK)
    else:
        f.T(x - 15, y + 7, label, 11, "end", fill=INK)


def opamp(f, x, yc, name, p_minus, p_plus, p_out):
    """Triangle from x to x+80, inputs at yc-15 (-) and yc+15 (+), output at (x+80, yc)."""
    f.P(f"M {x} {yc-40} L {x} {yc+40} L {x+80} {yc} Z", fill="#fafbfc", stroke=BOARD, sw=1.8)
    f.T(x + 9, yc - 10, "-", 13, weight="bold")
    f.T(x + 9, yc + 20, "+", 13, weight="bold")
    f.T(x + 32, yc + 4, name, 11, "middle", fill=BOARD, weight="bold")
    f.T(x - 6, yc - 20, p_minus, 10, "end", fill=MUTED)
    f.T(x - 6, yc + 29, p_plus, 10, "end", fill=MUTED)
    f.T(x + 88, yc - 6, p_out, 10, fill=MUTED)


def block(f, x, y, w, h, title, external=False):
    f.R(x, y, w, h, fill=EXT_FILL if external else "#e7f0fb",
        stroke=EXT_LINE if external else BOARD, sw=1.8, dash="6 4" if external else None, rx=6, name=title)
    if title:
        f.T(x + w / 2, y + 22, title, 13, "middle", weight="bold", fill=MUTED if external else INK)


def pin_l(f, x, y, text):     # label inside a block, pin on its left edge
    f.T(x + 10, y + 4, text, 11)


def pin_r(f, x, y, text):     # label inside a block, pin on its right edge
    f.T(x - 10, y + 4, text, 11, "end")


# ---------------- shared left part: laptop, Nano, MCP4922 ----------------
def left_part(f):
    # laptop (external)
    block(f, 20, 330, 130, 80, "Laptop", external=True)
    f.T(85, 378, "galvo.py", 11, "middle", fill=MUTED)
    wire(f, [(150, 370), (250, 370)])
    f.T(175, 362, "USB", 11, "middle", fill=MUTED)

    # Nano
    block(f, 250, 180, 180, 380, "Arduino Nano")
    pin_l(f, 250, 370, "USB")
    for y, nm in ((240, "D10"), (280, "D13"), (320, "D11"), (360, "D8"), (520, "D5")):
        pin_r(f, 430, y, nm)
    pin_l(f, 250, 226, "5V (top)")
    pin_l(f, 250, 546, "GND (bottom)")
    wire(f, [(340, 180), (340, 150)])
    flag(f, 340, 140, "+5V")
    gnd(f, 340, 560)

    # MCP4922
    block(f, 560, 180, 180, 280, "")
    f.T(650, 405, "MCP4922 (DAC)", 13, "middle", weight="bold")
    for x, num, nm in ((580, "1", "VDD"), (620, "9", "/SHDN"), (660, "13", "VREFA"), (700, "11", "VREFB")):
        f.T(x, 198, num, 10, "middle", fill=MUTED)
        f.T(x, 212, nm, 9, "middle", fill=INK)
        wire(f, [(x, 180), (x, 150)])
    wire(f, [(520, 150), (700, 150)])
    for x in (580, 620, 660):
        dot(f, x, 150)
    flag(f, 640, 126, "+5V")
    wire(f, [(640, 136), (640, 150)])
    dot(f, 640, 150)
    # 100 nF decoupling on VDD
    wire(f, [(520, 150), (520, 168)])
    cap_v(f, 520, 168, "100n", side="L")
    gnd(f, 520, 174)
    # SPI wires
    for y, (num, nm), lab in ((240, ("3", "/CS"), "chip select"), (280, ("4", "SCK"), "SPI clock"),
                              (320, ("5", "SDI"), "SPI data"), (360, ("8", "/LDAC"), "update X+Y")):
        wire(f, [(430, y), (560, y)])
        f.T(495, y - 6, lab, 10, "middle", fill=MUTED)
        pin_l(f, 560, y, f"{num} {nm}")
    # VSS
    f.T(650, 448, "12 VSS", 10, "middle", fill=INK)
    wire(f, [(650, 460), (650, 470)])
    gnd(f, 650, 470)
    # outputs
    pin_r(f, 740, 265, "VOUTA 14")
    pin_r(f, 740, 435, "VOUTB 10")


def driver_ext(f, x, ys):
    """External driver J2 block; ys = (y_X, y_G, y_Y)."""
    block(f, x, ys[0] - 60, 220, ys[2] - ys[0] + 100, "Galvo driver  J2", external=True)
    for y, t in zip(ys, ("X  (front pin)", "G  (middle pin)", "Y  (back pin)")):
        f.T(x + 14, y + 4, t, 12, fill=INK)


def connector(f, x, ys, names, title):
    f.R(x, ys[0] - 22, 54, ys[-1] - ys[0] + 44, fill="#ffffff", stroke=INK, sw=1.8, rx=3, name=title)
    for y, n in zip(ys, names):
        f.T(x + 27, y + 4, n, 11, "middle", weight="bold")
    f.T(x + 27, ys[0] - 30, title, 11, "middle", weight="bold")


def laser_ext(f, x, y):
    block(f, x, y - 40, 220, 76, "Laser TTL input", external=True)
    f.T(x + 110, y + 26, "optional, plus GND", 11, "middle", fill=MUTED)


# =====================================================================
# 1. Direct mode
# =====================================================================
f = Fig(1420, 900, "Interface board - direct mode")
f.T(30, 40, "Interface board - DIRECT MODE (no TL084)  -  build this today", 20, weight="bold")
f.T(30, 64, "Firmware: #define DIRECT_DRIVE 1.  DAC gives 0..5 V straight into the driver: 0 V = mirror centre, one quadrant only.", 12, fill=MUTED)
f.R(200, 100, 870, 610, fill="none", stroke=BOARD, sw=2, dash="10 6", rx=10, name="board")
f.T(214, 122, "YOUR INTERFACE BOARD", 12, fill=BOARD, weight="bold")
left_part(f)
YX, YG, YY = 265, 350, 435
for y in (YX, YY):
    wire(f, [(740, y), (840, y)])
    res_h(f, 840, 900, y, "100R")
    wire(f, [(900, y), (980, y)])
connector(f, 980, (YX, YG, YY), ("X", "G", "Y"), "J_OUT")
wire(f, [(980, YG), (950, YG)])
gnd(f, 950, YG)
f.T(870, YY + 28, "100R optional", 10, "middle", fill=MUTED)
for y in (YX, YG, YY):
    wire(f, [(1034, y), (1140, y)])
driver_ext(f, 1140, (YX, YG, YY))
# laser
wire(f, [(430, 520), (1140, 520)])
f.T(790, 514, "laser on/off (optional)", 10, "middle", fill=MUTED)
laser_ext(f, 1140, 520)
# PSU note
block(f, 1140, 600, 220, 100, "PSU (TF-DP35)", external=True)
f.T(1250, 648, "O3 -> driver J1 only.", 11, "middle", fill=INK)
f.T(1250, 666, "Nothing from the PSU", 11, "middle", fill=INK)
f.T(1250, 684, "goes to this board.", 11, "middle", fill=INK)

f.lines(30, 750, [
    ("Parts: Arduino Nano, MCP4922-E/P, one 100 nF capacitor. Optional: two 100 ohm resistors in the X and Y lines.", INK),
    ("Shield of the X/G/Y cable to GND at this board only. All grounds (Nano, DAC, J2 G) meet at one point.", INK),
    ("Blue solid = on your board. Grey dashed = external. +5V flags all join the Nano's 5V pin; ground symbols all join GND.", MUTED),
    ("Pin numbers are the chip's own (DIP-14). The drawing is about connections, not physical placement.", MUTED),
], 12, 21)
done(f, "interface_direct.svg", "Interface board wiring in direct mode: Nano and MCP4922 only, DAC straight to the driver.")

# =====================================================================
# 2. With TL084
# =====================================================================
f = Fig(1760, 1040, "Interface board - with TL084")
f.T(30, 40, "Interface board - WITH TL084 level shifter  -  final version", 20, weight="bold")
f.T(30, 64, "Firmware: #define DIRECT_DRIVE 0.  Each output = 2 x (Vdac - 2.5 V): DAC 0..5 V becomes -5..+5 V, code 2048 = centre, full field.", 12, fill=MUTED)
f.R(200, 100, 1240, 820, fill="none", stroke=BOARD, sw=2, dash="10 6", rx=10, name="board")
f.T(214, 122, "YOUR INTERFACE BOARD", 12, fill=BOARD, weight="bold")
left_part(f)


def diff_amp(yc, vout_y, name, pm, pp, po, label):
    """Difference amp: DAC output at vout_y (= yc+15) into +, VMID into -."""
    # + input path: DAC -> 10k -> node -> + ; node -> 20k -> GND
    wire(f, [(740, vout_y), (800, vout_y)])
    res_h(f, 800, 860, vout_y, "10k")
    wire(f, [(860, vout_y), (1000, vout_y)])
    dot(f, 930, vout_y)
    wire(f, [(930, vout_y), (930, vout_y + 20)])
    res_v(f, 930, vout_y + 20, vout_y + 60, "20k", side="L")
    wire(f, [(930, vout_y + 60), (930, vout_y + 70)])
    gnd(f, 930, vout_y + 70)
    # - input path: VMID -> 10k -> node -> - ; node -> 20k -> output
    ym = yc - 15
    flag(f, 790, ym, "VMID", col=BOARD)
    wire(f, [(810, ym), (870, ym)])
    res_h(f, 870, 925, ym, "10k")
    wire(f, [(925, ym), (1000, ym)])
    dot(f, 965, ym)
    wire(f, [(965, ym), (965, yc - 60), (1020, yc - 60)])
    res_h(f, 1020, 1080, yc - 60, "20k")
    wire(f, [(1080, yc - 60), (1130, yc - 60), (1130, yc)])
    opamp(f, 1000, yc, name, pm, pp, po)
    wire(f, [(1080, yc), (1200, yc)])
    dot(f, 1130, yc)
    res_h(f, 1200, 1260, yc, "100R")
    wire(f, [(1260, yc), (1330, yc)])
    f.T(1165, yc + 18, label, 10, "middle", fill=MUTED)


YX, YY = 250, 420
diff_amp(YX, 265, "U2A", "2", "3", "1", "X -5..+5V")
diff_amp(YY, 435, "U2B", "6", "5", "7", "Y -5..+5V")
YG = 335
connector(f, 1330, (YX, YG, YY), ("X", "G", "Y"), "J_OUT")
wire(f, [(1330, YG), (1300, YG)])
gnd(f, 1300, YG)
for y in (YX, YG, YY):
    wire(f, [(1384, y), (1480, y)])
driver_ext(f, 1480, (YX, YG, YY))

# laser
wire(f, [(430, 520), (1480, 520)])
f.T(1100, 514, "laser on/off (optional)", 10, "middle", fill=MUTED)
laser_ext(f, 1480, 520)

# VMID generator: 5V -> 10k -> node -> 10k -> GND, 100n, follower U2C
flag(f, 640, 610, "+5V")
wire(f, [(640, 620), (640, 630)])
res_v(f, 640, 630, 670, "10k", side="L")
wire(f, [(640, 670), (640, 700)])
dot(f, 640, 685)
res_v(f, 640, 700, 740, "10k", side="L")
wire(f, [(640, 740), (640, 750)])
gnd(f, 640, 750)
wire(f, [(640, 685), (700, 685)])
dot(f, 700, 685)
wire(f, [(700, 685), (700, 700)])
cap_v(f, 700, 700, "100n")
gnd(f, 700, 706)
wire(f, [(700, 685), (800, 685)])
opamp(f, 800, 670, "U2C", "9", "10", "8")
wire(f, [(880, 670), (940, 670)])
dot(f, 910, 670)
wire(f, [(910, 670), (910, 615), (785, 615), (785, 655), (800, 655)])
flag(f, 975, 670, "VMID", col=BOARD)
f.T(840, 758, "2.5 V mid-point (VMID)", 11, "middle", fill=MUTED)
f.T(840, 774, "feeds both 10k inputs above", 11, "middle", fill=MUTED)

# TL084 supply and PSU O6
YP, Y0, YN = 660, 720, 780
connector(f, 1330, (YP, Y0, YN), ("+15", "0V", "-15"), "J_PWR")
for y in (YP, Y0, YN):
    wire(f, [(1384, y), (1480, y)])
block(f, 1480, 610, 220, 220, "PSU output O6", external=True)
f.T(1494, YP + 4, "+15 V  (right pin)", 12)
f.T(1494, Y0 + 4, "0 V    (middle pin)", 12)
f.T(1494, YN + 4, "-15 V  (left pin)", 12)
f.T(1590, 816, "pin order assumed: measure", 10, "middle", fill=AMBER)
f.R(1060, YP - 11, 120, 22, fill="#ffffff", stroke=BOARD, sw=1.4, rx=3, name="vplus")
f.T(1120, YP + 4, "U2 pin 4  V+", 11, "middle", weight="bold")
f.R(1060, YN - 11, 120, 22, fill="#ffffff", stroke=BOARD, sw=1.4, rx=3, name="vminus")
f.T(1120, YN + 4, "U2 pin 11 V-", 11, "middle", weight="bold")
wire(f, [(1180, YP), (1330, YP)])
wire(f, [(1180, YN), (1330, YN)])
wire(f, [(1150, Y0), (1330, Y0)])
gnd(f, 1150, Y0)
dot(f, 1220, YP)
wire(f, [(1220, YP), (1220, YP + 24)])
cap_v(f, 1220, YP + 24, "100n+10u")
wire(f, [(1220, YP + 30), (1220, Y0)])
dot(f, 1220, Y0)
dot(f, 1220, YN)
wire(f, [(1220, YN), (1220, YN - 24)])
cap_v(f, 1220, YN - 30, "100n+10u")
wire(f, [(1220, YN - 30), (1220, Y0)])

f.lines(30, 960, [
    ("Use shielded 3-core cable for X/G/Y, shield to GND at this board only. U2 = TL084 (DIP-14). Spare amp U2D: pin 12 to GND, pin 13 tied to pin 14. 1% resistors. Caps: 100 nF ceramic + 10 uF/25 V electrolytic per rail, close to U2.", INK),
    ("Blue solid = on your board. Grey dashed = external. Matching flags (+5V, VMID) are connected; ground symbols all join one GND point with the PSU 0 V.", MUTED),
], 12, 21)
done(f, "interface_tl084.svg", "Interface board wiring with the TL084 level shifter, VMID reference and +/-15 V supply.")

bad = 0
for k, v in results.items():
    print(f"{k}: {len(v)} problems")
    for p in v:
        print("   ", p)
    bad += len(v)
sys.exit(1 if bad else 0)
