"""Full board diagrams (used by docs/open_questions.html).
Usage: python3 build_board.py [out_dir]   (default: docs/diagrams)"""
import sys
from pathlib import Path
from svgkit import Fig, ic, legend, INK, MUTED, OK, AMBER, RED

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
OUT.mkdir(parents=True, exist_ok=True)
WIRE = {"red": "#d32f2f", "white": "#e8e8e8", "black": "#222222", "yellow": "#f2c200"}
SEQ = ["red", "white", "black", "black", "yellow", "white", "red"]
results = {}


def done(f, name, desc):
    f.save(OUT / name, desc)
    results[name] = f.check()


# =====================================================================
# 1. Driver board map
# =====================================================================
f = Fig(1500, 940, "Galvo driver board - connector map")
f.T(40, 42, "Galvo driver board (purple) - top view and connector pinouts", 20, weight="bold")
f.T(40, 66, "Front edge = trimpots, at the bottom. Drawn from photos P01-P03 in docs/photos. Positions approximate, not to scale.", 12, fill=MUTED)

BX, BY, BW, BH = 80, 170, 740, 520
f.R(BX, 120, BW, 44, fill="#dcdfe3", stroke="#8c959f", name="bracket")
f.T(450, 147, "aluminium bracket = heatsink (BACK edge)", 12, "middle", fill=MUTED)
f.R(BX, BY, BW, BH, fill="#f4eefb", stroke="#6b3fa0", sw=2, name="board")
f.T(450, 714, "FRONT edge (trimpots toward you)", 12, "middle", fill=MUTED)

# TO-220 on bracket
for x, nm in ((96, "Q1"), (734, "Q2")):
    f.R(x, 126, 70, 32, fill="#30363d", stroke="#30363d", dash=None, name=nm)
    f.T(x + 35, 147, nm, 12, "middle", fill="#ffffff", weight="bold")
# electrolytics
for cx, nm in ((300, "C1"), (370, "C2")):
    f.C(cx, 214, 26, fill="#eef7f0", stroke="#2d6a4f", name=nm)
    f.T(cx, 218, nm, 12, "middle")

# J1 power (red)
f.R(470, 188, 100, 36, fill="#fde2df", stroke="#d32f2f", sw=1.8, name="J1")
for i, (px, lab, col) in enumerate(((488, "+15", AMBER), (520, "0V", OK), (552, "-15", AMBER))):
    f.C(px, 206, 5, fill="#b0b7c0", stroke="#57606a", sw=1, name=f"J1p{i}")
    f.T(px, 240, lab, 11, "middle", fill=col, weight="bold")
f.T(580, 211, "J1 power in (red)", 12, weight="bold")

# J4 position out
f.R(470, 252, 100, 32, fill="#ffffff", stroke=INK, name="J4")
for i, (px, lab) in enumerate(((488, "PY"), (520, "G"), (552, "PX"))):
    f.C(px, 268, 5, fill="#b0b7c0", stroke="#57606a", sw=1, name=f"J4p{i}")
    f.T(px, 300, lab, 11, "middle", fill=OK if lab == "G" else AMBER, weight="bold")
f.T(580, 273, "J4 position out", 12, weight="bold")

# ICs
for x, nm in ((150, "U1"), (240, "U2"), (600, "U3"), (690, "U4")):
    f.R(x, 330, 70, 44, fill="#30363d", stroke="#30363d", name=nm)
    f.T(x + 35, 356, nm, 12, "middle", fill="#ffffff", weight="bold")
f.T(445, 389, "U1-U4: SOIC-14", 11, "middle", fill=MUTED)
f.R(470, 436, 60, 36, fill="#30363d", stroke="#30363d", dash="5 3", name="U5")
f.T(500, 458, "U5", 12, "middle", fill="#ffffff", weight="bold")
f.T(538, 459, "SOP-8 (pos. approx.)", 11, fill=AMBER)

# R100 current-sense resistors
f.R(640, 236, 44, 20, fill="#30363d", stroke="#30363d", name="R2")
f.T(662, 250, "R2", 11, "middle", fill="#ffffff")
f.R(150, 470, 44, 20, fill="#30363d", stroke="#30363d", dash="4 3", name="R1")
f.T(172, 484, "R1", 11, "middle", fill="#ffffff")
# TO-92
for x, nm in ((130, "Q3"), (742, "Q4")):
    f.R(x, 424, 34, 26, fill="#30363d", stroke="#30363d", rx=12, name=nm)
    f.T(x + 17, 441, nm, 11, "middle", fill="#ffffff")
# glass diode
f.R(150, 520, 30, 12, fill="#f08c2e", stroke="#b35900", rx=5, name="D1")
f.T(188, 530, "D1", 11)

# Galvo connectors JX (left edge) / JY (right edge): 7 positions, back -> front
def galvo_conn(x, side, nm, visible):
    f.R(x, 196, 34, 208, fill="#ffffff", stroke=INK, sw=1.6, name=nm)
    for i, c in enumerate(SEQ):
        yy = 214 + 28 * i
        seen = visible[i]
        f.C(x + 17, yy, 7, fill=WIRE[c] if seen else "#ffffff", stroke="#57606a" if seen else RED,
            sw=1.2, dash=None if seen else "3 2", name=f"{nm}w{i}")
        if side == "L":
            f.T(x - 8, yy + 4, c if seen else c + "?", 11, "end", fill=INK if seen else RED)
            f.T(x + 42, yy + 4, str(i + 1), 11, fill=MUTED)
        else:
            f.T(x + 42, yy + 4, c if seen else c + "?", 11, fill=INK if seen else RED)
            f.T(x - 8, yy + 4, str(i + 1), 11, "end", fill=MUTED)

galvo_conn(82, "L", "JX", [True] * 7)
galvo_conn(784, "R", "JY", [True, False, True, True, True, False, True])
f.T(140, 214, "X", 16, weight="bold", fill="#6b3fa0")
f.T(150, 236, "JX", 12, weight="bold")
f.T(756, 214, "Y", 16, "end", weight="bold", fill="#6b3fa0")
f.T(752, 236, "JY", 12, "end", weight="bold")

# Trimpots + J2
def trim(x, nm):
    f.R(x, 590, 46, 70, fill="#2f80ed", stroke="#1b5fb8", name=nm)
    f.C(x + 23, 608, 7, fill="#d4a017", stroke="#8a6a0a", sw=1, name=nm + "s")
    f.T(x + 23, 646, nm, 11, "middle", fill="#ffffff", weight="bold")

for x, nm in ((96, "VR1"), (190, "VR2"), (242, "VR3"), (294, "VR4"),
              (560, "VR5"), (612, "VR6"), (664, "VR7"), (752, "VR8")):
    trim(x, nm)
f.R(432, 566, 36, 100, fill="#ffffff", stroke=INK, sw=1.6, name="J2")
for i, lab in enumerate(("Y", "G", "X")):
    yy = 586 + 30 * i
    f.C(450, yy, 5, fill="#b0b7c0", stroke="#57606a", sw=1, name=f"J2p{i}")
    f.T(478, yy + 4, lab, 12, fill=AMBER, weight="bold")
f.T(410, 600, "J2", 12, "end", weight="bold")
f.T(410, 616, "signal", 11, "end")
f.T(410, 631, "in", 11, "end")
f.T(450, 683, "back: Y / middle: G / front: X", 11, "middle", fill=AMBER)

# key under board
f.lines(80, 750, [
    "Q1,Q2 TO-220 power stages on the bracket   C1,C2 bulk electrolytics   U1-U4 SOIC-14   U5 SOP-8",
    "Q3,Q4 TO-92 next to each galvo plug   R1,R2 'R100' = 0.1 ohm sense   VR1-VR8 'W103' 10 kohm trimpots",
    "D1 orange glass diode (front-left)   R1 and U5 positions are approximate (dashed).",
], 12, 19)
legend(f, 80, 830)

# right panel: pinout tables
x0 = 880
y = 190
f.T(x0, y, "Connector pinouts", 16, weight="bold")
y += 30
y = f.lines(x0, y, [
    ("J1  POWER IN - red 3-pin housing", INK, "bold"),
    ("  left    Vin+   +15 V   seller's label", AMBER),
    ("  middle  GND    0 V     measured = J4 G", OK),
    ("  right   -Vin   -15 V   seller's label", AMBER),
    ("  left/right as seen from the front.", MUTED),
    "",
    ("J2  XY SIGNAL IN - white 3-pin, vertical", INK, "bold"),
    ("  back    Y   +/-5 V    seller's label", AMBER),
    ("  middle  G   0 V       seller's label", AMBER),
    ("  front   X   +/-5 V    seller's label", AMBER),
    ("  3 pins seen in photos P01, P03. Single-ended,", MUTED),
    ("  about 100 kohm input (seller).", MUTED),
    "",
    ("J4  POSITION OUT - white 3-pin, horizontal", INK, "bold"),
    ("  left PY / middle G / right PX  seller's label", AMBER),
    ("  middle G = J1 middle: shorted (meter, 17 Dec)", OK),
    ("  Mirror feedback, about 1 kohm. Leave it", MUTED),
    ("  unconnected; never feed power into it.", MUTED),
    "",
    ("JX, JY  GALVO - white 7-pin (not 6-pin)", INK, "bold"),
    ("  Numbered 1-7 from the back (bracket) end:", INK),
    ("  1 red  2 white  3 black  4 black", INK),
    ("  5 yellow  6 white  7 red", INK),
    ("  JX colours clear in photo P02.", OK),
    ("  JY: wires 2 and 6 hidden in the photos.", RED),
    ("  Job of each wire: UNKNOWN (galvo sheet).", RED),
    ("  Pre-wired: don't re-pin, don't hot-plug.", MUTED),
    "",
    ("No pin-1 mark is visible on any connector.", RED, "bold"),
    ("'left/middle/right', 'back/front' and 1-7 are", MUTED),
    ("our own labels, not the maker's pin numbers.", MUTED),
], 12, 19)
done(f, "board_driver_map.svg", "Top view of the galvo driver board with every connector and its pinout.")

# =====================================================================
# 2. Driver board parts
# =====================================================================
f = Fig(1500, 1010, "Galvo driver board - part pinouts")
f.T(40, 42, "Galvo driver board - pinout of each part", 20, weight="bold")
f.T(40, 66, "Top views. None of the part markings could be read in the photos, so every chip pinout here is the standard one for that part type.", 12, fill=MUTED)

quad = ["OUT1", "IN1-", "IN1+", "V+", "IN2+", "IN2-", "OUT2", "OUT3", "IN3-", "IN3+", "V-", "IN4+", "IN4-", "OUT4"]
ic(f, 170, 150, [(p, AMBER) for p in quad], "U1, U2, U3, U4  (SOIC-14, x4)",
   "standard quad op-amp pinout ASSUMED", status=AMBER)
f.lines(60, 420, [
    ("Marking on the chips not readable. ST logo seen.", MUTED),
    ("If they are LM324 / TL074-class (most likely),", MUTED),
    ("pin 4 = +15 V and pin 11 = -15 V (or 0 V).", MUTED),
], 11, 17)

dual = ["OUT1", "IN1-", "IN1+", "V- / GND", "IN2+", "IN2-", "OUT2", "V+"]
ic(f, 640, 150, [(p, AMBER) for p in dual], "U5  (SOP-8, beside J2)",
   "AiP358 per seller (LM358 clone)", status=AMBER, centre="dual op-amp")
f.lines(560, 420, [
    ("Probably the input buffer for J2.", MUTED),
    ("Marking not readable in the photos.", MUTED),
], 11, 17)

# trimpot
tx = 1110
f.T(tx + 60, 120, "VR1-VR8  (W103, 3296-type)", 13, "middle", weight="bold")
f.T(tx + 60, 138, "10 kohm multiturn", 11, "middle", fill=OK)
f.R(tx, 160, 120, 90, fill="#2f80ed", stroke="#1b5fb8", name="trim")
f.C(tx + 96, 182, 10, fill="#d4a017", stroke="#8a6a0a", name="trimscrew")
f.T(tx + 40, 214, "W103", 13, "middle", fill="#ffffff", weight="bold")
for i, (lab, sub) in enumerate((("1", "end"), ("2", "wiper"), ("3", "end"))):
    px = tx + 20 + 40 * i
    f.R(px - 3, 250, 6, 26, fill="#c9ced6", stroke="#8c959f", sw=1, rx=1, name=f"tleg{i}")
    f.T(px, 294, lab, 12, "middle", weight="bold")
    f.T(px, 310, sub, 11, "middle", fill=MUTED)
f.lines(1040, 345, [
    ("Which trimpot sets what (size, gain,", RED),
    ("damping) is UNKNOWN. Factory-tuned:", RED),
    ("photograph and mark before touching.", MUTED),
], 11, 17)

# Row 2: TO-220 power stage
y2 = 560
f.T(220, y2 - 50, "Q1, Q2  (TO-220 on the bracket)", 13, "middle", weight="bold")
f.T(220, y2 - 32, "IF 5-lead TDA2030 / LM1875 class - ASSUMED", 11, "middle", fill=AMBER)
f.R(140, y2, 160, 34, fill="#c9ced6", stroke="#8c959f", name="tab")
f.C(220, y2 + 17, 9, fill="#ffffff", stroke="#8c959f", name="tabhole")
f.R(140, y2 + 34, 160, 70, fill="#30363d", stroke="#30363d", dash="6 4", name="q1body")
f.T(220, y2 + 74, "front face", 11, "middle", fill="#ffffff")
names = ["IN+", "IN-", "V-", "OUT", "V+"]
for i, nm in enumerate(names):
    px = 156 + 32 * i
    f.R(px - 3, y2 + 104, 6, 40, fill="#c9ced6", stroke="#8c959f", sw=1, rx=1, name=f"qleg{i}")
    f.T(px, y2 + 162, str(i + 1), 12, "middle", weight="bold")
    f.T(px, y2 + 178, nm, 11, "middle", fill=AMBER)
f.lines(70, y2 + 210, [
    ("Number of leads not confirmed (3 or 5).", RED),
    ("On TDA2030/LM1875 the tab is pin 3 (V-),", AMBER),
    ("so the tab may sit at -15 V: keep tools off.", AMBER),
], 11, 17)

# TO-92
qx = 640
f.T(qx, y2 - 50, "Q3, Q4  (TO-92, next to each galvo plug)", 13, "middle", weight="bold")
f.T(qx, y2 - 32, "identity UNKNOWN", 11, "middle", fill=RED)
f.P(f"M {qx-40} {y2+70} L {qx-40} {y2+20} A 40 40 0 0 1 {qx+40} {y2+20} L {qx+40} {y2+70} Z",
    fill="#30363d", stroke="#30363d")
f.R(qx - 50, y2 - 24, 100, 92, fill="none", stroke=RED, dash="6 4", name="to92")
f.T(qx, y2 + 52, "flat face", 11, "middle", fill="#ffffff")
for i in range(3):
    px = qx - 24 + 24 * i
    f.R(px - 2, y2 + 70, 4, 40, fill="#c9ced6", stroke="#8c959f", sw=1, rx=1, name=f"tleg92{i}")
    f.T(px, y2 + 128, str(i + 1), 12, "middle", weight="bold")
f.lines(qx - 150, y2 + 160, [
    ("Likely a small regulator or transistor", RED),
    ("feeding the galvo's position-sensor LED.", RED),
    ("Pins 1-2-3 counted left to right, flat face", MUTED),
    ("toward you. Read the marking to know more.", MUTED),
], 11, 17)

# R100 + electrolytic
rx_ = 960
f.T(rx_ + 60, y2 - 50, "R1, R2  ('R100')", 13, "middle", weight="bold")
f.T(rx_ + 60, y2 - 32, "0.1 ohm current sense", 11, "middle", fill=OK)
f.R(rx_ + 20, y2 + 10, 80, 34, fill="#30363d", stroke="#30363d", name="r100")
f.T(rx_ + 60, y2 + 32, "R100", 12, "middle", fill="#ffffff", weight="bold")
f.L(rx_ - 10, y2 + 27, rx_ + 20, y2 + 27, check=False)
f.L(rx_ + 100, y2 + 27, rx_ + 130, y2 + 27, check=False)
f.lines(rx_ - 20, y2 + 80, [
    ("Not polarised (2 ends).", MUTED),
    ("R2 seen near JY (photo P01).", OK),
    ("R1 near JX: position likely.", AMBER),
], 11, 17)

cx_ = 1300
f.T(cx_, y2 - 50, "C1, C2  (electrolytic)", 13, "middle", weight="bold")
f.T(cx_, y2 - 32, "+/-15 V bulk storage", 11, "middle", fill=OK)
f.C(cx_, y2 + 30, 34, fill="#eef7f0", stroke="#2d6a4f", name="ecap")
f.R(cx_ - 34, y2 + 18, 18, 24, fill="#9aa5b1", stroke="#9aa5b1", rx=0, name="stripe")
f.T(cx_ + 8, y2 + 35, "+", 14, "middle", weight="bold")
for dx in (-12, 12):
    f.R(cx_ + dx - 2, y2 + 64, 4, 24, fill="#c9ced6", stroke="#8c959f", sw=1, rx=1, name=f"cleg{dx}")
f.T(cx_ - 12, y2 + 104, "-", 13, "middle", weight="bold", fill=OK)
f.T(cx_ + 12, y2 + 104, "+", 13, "middle", weight="bold", fill=OK)
f.T(cx_, y2 + 124, "stripe marks the - leg", 11, "middle", fill=OK)
f.lines(cx_ - 120, y2 + 160, [
    ("Value not readable. Useful as test", MUTED),
    ("points: one cap's legs = +15 V and 0 V,", MUTED),
    ("the other's = 0 V and -15 V.", MUTED),
], 11, 17)

legend(f, 60, 900)
f.lines(760, 920, [
    ("To settle U1-U5, Q1-Q4: take sharp close-up photos of each", INK),
    ("marking with a phone flash at an angle, then compare.", INK),
], 12, 19)
done(f, "board_driver_parts.svg", "Pinouts of the chips, transistors, trimpots, resistors and capacitors on the galvo driver board.")

# =====================================================================
# 3. Galvo 7-pin cable
# =====================================================================
f = Fig(1400, 960, "Galvo 7-pin cable")
f.T(40, 42, "Galvo motor to driver - 7-pin cable (X and Y identical)", 20, weight="bold")
f.T(40, 66, "Drawn from photos P01, P02, P04 and P05. The same 7-colour order is seen at both ends.", 12, fill=MUTED)

# galvo body
f.R(60, 230, 200, 150, fill="#30363d", stroke="#30363d", name="galvo")
f.T(160, 290, "galvo motor", 13, "middle", fill="#ffffff", weight="bold")
f.T(160, 312, "X2607 4589 or", 11, "middle", fill="#ffffff")
f.T(160, 328, "Y2607 4589", 11, "middle", fill="#ffffff")
f.R(260, 200, 26, 210, fill="#6b3fa0", stroke="#6b3fa0", name="sensorpcb")
f.T(160, 430, "purple sensor board", 11, "middle", fill=MUTED)
f.T(160, 446, "on the back of the motor", 11, "middle", fill=MUTED)
f.R(286, 214, 34, 186, fill="#ffffff", stroke=INK, sw=1.6, name="galvoplug")
f.T(303, 196, "plug on galvo", 11, "middle", weight="bold")

f.R(880, 214, 34, 186, fill="#ffffff", stroke=INK, sw=1.6, name="drvplug")
f.T(897, 196, "JX / JY on driver", 11, "middle", weight="bold")

for i, c in enumerate(SEQ):
    yy = 230 + 26 * i
    f.C(303, yy, 7, fill=WIRE[c], stroke="#57606a", sw=1.2, name=f"gp{i}")
    f.C(897, yy, 7, fill=WIRE[c], stroke="#57606a", sw=1.2, name=f"dp{i}")
    for xa, xb in ((312, 500), (700, 888)):
        f.L(xa, yy, xb, yy, stroke=WIRE[c] if c != "white" else "#bdbdbd", sw=4, check=True)
    f.T(1000, yy + 4, f"{i + 1}  {c:<6}  ?", 12, fill=INK)
f.R(500, 216, 200, 182, fill="#9aa5b1", stroke="#57606a", name="splice")
f.T(600, 292, "2 grey cables", 12, "middle", fill="#ffffff", weight="bold")
f.T(600, 310, "joined under", 12, "middle", fill="#ffffff", weight="bold")
f.T(600, 328, "heat-shrink", 12, "middle", fill="#ffffff", weight="bold")
f.T(1000, 196, "#  colour  job", 12, fill=MUTED, weight="bold")

f.lines(60, 500, [
    ("What is certain", OK, "bold"),
    ("- 7 wires per galvo (the old notes said 6). Order at both ends: red, white, black, black, yellow, white, red.", INK),
    ("- Yellow sits next to one end (position 5), so it tells you which way round a plug goes. Position 1 = the red wire far from yellow.", INK),
    ("- On the driver, position 1 is at the back (bracket) end of JX.", INK),
    "",
    ("What is NOT known", RED, "bold"),
    ("- Which wire is the coil (+/-), sensor LED, photodiodes, 0 V, supply. The maker's pin 1 is not marked.", RED),
    ("- Whether the two grey cables are spliced 1:1 under the heat-shrink (assumed, because both ends match).", AMBER),
    ("- Connector series and pitch (JST PH 2.0 mm or XH 2.5 mm?): measure across the 7 pins with calipers.", AMBER),
    ("- JY: wires 2 and 6 are hidden in the photos; assumed to match JX.", AMBER),
    "",
    ("You only need this if a cable is damaged. How to find each wire's job (power OFF, plug pulled from the driver):", INK, "bold"),
    ("1. Ohms across all 21 pairs at the loose plug. The coil is the one pair that reads a few ohms (often 1-10 ohm).", INK),
    ("2. Diode mode on the rest: an IR LED reads about 1.0-1.4 V one way only; photodiodes about 0.4-0.7 V one way.", INK),
    ("3. What is left is the sensor board's supply and 0 V. Write the result into this sheet before re-pinning anything.", INK),
], 12, 21)
legend(f, 60, 856)
done(f, "board_galvo_cable.svg", "The 7-wire cable between each galvo motor and the driver board, with what is and is not known.")

# =====================================================================
# 4. PSU TF-DP35
# =====================================================================
f = Fig(1400, 940, "TF-DP35 power supply connectors")
f.T(40, 42, "Power supply TF-DP35 (V3.0) - connectors", 20, weight="bold")
f.T(40, 66, "Top view as in photo P12: DC outputs at the top, mains input at the bottom, metal bracket on the left. Not to scale.", 12, fill=MUTED)

PX, PY, PW, PH = 200, 120, 540, 700
f.R(PX - 40, PY, 40, PH, fill="#dcdfe3", stroke="#8c959f", name="psubracket")
f.R(PX, PY, PW, PH, fill="#fbf3dc", stroke="#a08a4a", sw=2, name="psuboard")
f.R(PX + 2, 520, PW - 4, PH - 402, fill="#fde2df", stroke="none", sw=0, name="primary", rx=0)
f.L(PX, 520, PX + PW, 520, stroke=RED, sw=1.6, dash="8 5", check=True)
f.T(PX + PW - 10, 510, "isolation barrier (T1 / PC1)", 11, "end", fill=RED)
f.T(PX + 20, 548, "PRIMARY: 230 VAC and ~325 VDC - never touch when plugged in", 12, fill=RED, weight="bold")
f.T(PX + 20, 500, "SECONDARY: +/-15 V", 12, fill=OK, weight="bold")

hx = [260, 390, 520]
for r, yy in enumerate((140, 206)):
    for c, x in enumerate(hx):
        oid = f"O{r * 3 + c + 1}"
        full = (c == 2)
        f.R(x, yy, 112, 58, fill="#ffffff", stroke=INK if full else AMBER, sw=1.6,
            dash=None if full else "6 4", name=oid)
        f.T(x + 56, yy + 18, oid + (" 3 pins" if full else " 2 pins"), 11, "middle",
            fill=OK if full else AMBER, weight="bold")
        for k in range(3):
            px = x + 26 + 30 * k
            if full:
                f.C(px, yy + 40, 6, fill="#b0b7c0", stroke="#57606a", sw=1, name=f"{oid}p{k}")
            else:
                f.C(px, yy + 40, 6, fill="#ffffff", stroke=AMBER, sw=1, dash="2 2", name=f"{oid}p{k}")
f.T(316, 290, "-", 13, "middle", fill=AMBER, weight="bold")
f.T(346, 290, "GND", 11, "middle", fill=AMBER, weight="bold")
f.T(376, 290, "+", 13, "middle", fill=AMBER, weight="bold")
f.T(410, 290, "<- silkscreen order next to the 2-pin rows", 11, fill=AMBER)
f.T(576, 314, "assumed same order for O3/O6", 11, "middle", fill=AMBER)
f.C(680, 170, 9, fill="#3fb950", stroke="#1a7f37", name="led1")
f.T(680, 196, "LED1", 11, "middle")

f.R(300, 360, 180, 80, fill="#f2e05a", stroke="#a08a4a", name="T1")
f.T(390, 405, "T1 transformer", 11, "middle")
f.R(520, 380, 50, 30, fill="#30363d", stroke="#30363d", name="PC1")
f.T(545, 400, "PC1", 11, "middle", fill="#ffffff")
f.C(300, 640, 50, fill="#8b4a3c", stroke="#5a2e24", name="hvcap")
f.T(300, 645, "C1", 12, "middle", fill="#ffffff", weight="bold")
f.T(300, 710, "stays charged", 11, "middle", fill=RED)
f.T(300, 726, "after unplugging", 11, "middle", fill=RED)
f.R(420, 650, 80, 26, fill="#30363d", stroke="#30363d", name="F1")
f.T(460, 667, "F1 T2.5A", 11, "middle", fill="#ffffff")
f.R(560, 740, 110, 52, fill="#ffffff", stroke=INK, sw=1.6, name="ACIN")
for k, lab in enumerate(("L", "N")):
    f.C(590 + 50 * k, 766, 6, fill="#b0b7c0", stroke="#57606a", sw=1, name=f"acp{k}")
f.T(615, 730, "AC IN 100-240V", 11, "middle", weight="bold")
f.T(615, 808, "L / N (either way)", 11, "middle", fill=AMBER)

x0 = 800
y = f.lines(x0, 150, [
    ("DC outputs (6 white 3-position housings)", INK, "bold"),
    "",
    ("O3 and O6 - the column next to LED1", OK, "bold"),
    ("  all 3 pins fitted (photos P13, P14)", OK),
    ("  left    -15 V   assumed from silkscreen", AMBER),
    ("  middle  0 V     assumed", AMBER),
    ("  right   +15 V   assumed", AMBER),
    ("  -> use these two: one for driver J1,", INK),
    ("     one for the interface board TL084.", INK),
    "",
    ("O1, O2, O4, O5 - only 2 of 3 pins fitted", AMBER, "bold"),
    ("  Which 2 positions, and which rail they", RED),
    ("  carry, is UNKNOWN. Don't use until", RED),
    ("  measured.", RED),
    "",
    ("AC input - white 2-pin, 'AC100-240V'", INK, "bold"),
    ("  Live and Neutral. There is no earth pin:", INK),
    ("  earth the bracket with a ring terminal.", INK),
    "",
    ("Ratings (label, photo P15)", INK, "bold"),
    ("  V1 +15 V 2.2 A     V2 -15 V 0.8 A", OK),
    ("  Input 100-240 VAC, 47/60 Hz", OK),
    "",
    ("Check before first use", INK, "bold"),
    ("  PSU alone, nothing plugged in: meter", INK),
    ("  black on the middle pin of O3, red on", INK),
    ("  each outer pin. Expect -15 V and +15 V.", INK),
    ("  Repeat on O6.", INK),
], 12, 19)
legend(f, 800, y + 20)
done(f, "board_psu.svg", "Connectors of the TF-DP35 +/-15 V power supply and which outputs are safe to use.")

bad = 0
for k, v in results.items():
    print(f"{k}: {len(v)} problems")
    for p in v:
        print("   ", p)
    bad += len(v)
sys.exit(1 if bad else 0)
