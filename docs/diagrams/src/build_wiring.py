"""Pinout SVGs for only the pins you wire to (used by docs/wiring.html).
Usage: python3 build_wiring.py [out_dir]   (default: docs/diagrams)"""
import sys
from pathlib import Path
from svgkit import Fig, ic, INK, MUTED, OK, AMBER, RED

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
OUT.mkdir(parents=True, exist_ok=True)
results = {}


def done(f, name, desc):
    f.save(OUT / name, desc)
    results[name] = f.check()


def pin3(f, x, y, labels, nm, fill, stroke):
    """Horizontal 3-pin housing, 270 wide; labels: list of (l1, c1, l2, l3)."""
    f.R(x, y, 270, 64, fill=fill, stroke=stroke, sw=2, name=nm)
    for i, (l1, c1, l2, l3) in enumerate(labels):
        px = x + 45 + 90 * i
        f.C(px, y + 32, 9, fill="#b0b7c0", stroke="#57606a", sw=1.2, name=f"{nm}p{i}")
        f.T(px, y + 92, l1, 14, "middle", fill=c1, weight="bold")
        f.T(px, y + 112, l2, 11, "middle", fill=c1)
        f.T(px, y + 130, l3, 11, "middle", fill=INK)


# ---------------- Driver J1 + J2 ----------------
f = Fig(1000, 420, "Driver plugs you connect")
f.T(30, 36, "Galvo driver board - the two plugs you connect", 18, weight="bold")
f.T(30, 58, "Seen from the front of the driver (trimpots toward you).", 12, fill=MUTED)
f.T(60, 110, "J1  power in (red 3-pin)", 14, weight="bold")
pin3(f, 60, 130, [("+15 V", AMBER, "seller", "from PSU +15"),
                  ("0 V", OK, "measured", "from PSU 0 V"),
                  ("-15 V", AMBER, "seller", "from PSU -15")], "J1", "#fde2df", "#d32f2f")
f.lines(60, 300, [("left / middle / right", MUTED), ("Lead comes from PSU output O3.", INK)], 12, 19)

f.T(560, 110, "J2  XY signal in (white 3-pin)", 14, weight="bold")
f.R(600, 130, 56, 200, fill="#ffffff", stroke=INK, sw=2, name="J2")
rows = [("back", "Y", "Y-axis command, -5..+5 V", "<- TL084 pin 7 via 100 ohm"),
        ("middle", "G", "signal ground", "<- interface board GND"),
        ("front", "X", "X-axis command, -5..+5 V", "<- TL084 pin 1 via 100 ohm")]
for i, (pos, nm, l1, l2) in enumerate(rows):
    yy = 160 + 70 * i
    f.C(628, yy, 9, fill="#b0b7c0", stroke="#57606a", sw=1.2, name=f"J2p{i}")
    f.T(590, yy + 4, pos, 11, "end", fill=MUTED)
    f.T(672, yy + 5, nm, 15, fill=AMBER, weight="bold")
    f.T(694, yy + 4, l1, 12, fill=INK)
    f.T(694, yy + 22, l2, 11, fill=MUTED)
f.lines(30, 372, [
    ("Orange = seller's label, not yet measured. Green = measured. 0 V on X or Y = mirror centred.", MUTED),
    ("Use shielded 3-core cable for J2; shield to GND at the interface-board end only.", MUTED),
], 11, 18)
done(f, "wiring_driver_plugs.svg", "Driver board power plug J1 and signal plug J2, with what each pin does.")

# ---------------- PSU ----------------
f = Fig(1000, 400, "PSU outputs you use")
f.T(30, 36, "Power supply TF-DP35 - the outputs you use", 18, weight="bold")
f.T(30, 58, "Seen from above, DC outputs at the top (as in photo P12). Only O3 and O6 have all 3 pins.", 12, fill=MUTED)
f.T(60, 110, "O3  -> driver J1", 14, weight="bold")
pin3(f, 60, 130, [("-15 V", AMBER, "assumed", "J1 right"),
                  ("0 V", AMBER, "assumed", "J1 middle"),
                  ("+15 V", AMBER, "assumed", "J1 left")], "O3", "#ffffff", INK)
f.T(400, 110, "O6  -> interface board", 14, weight="bold")
pin3(f, 400, 130, [("-15 V", AMBER, "assumed", "TL084 pin 11"),
                   ("0 V", AMBER, "assumed", "common GND"),
                   ("+15 V", AMBER, "assumed", "TL084 pin 4")], "O6", "#ffffff", INK)
f.T(740, 110, "AC in  (2-pin)", 14, weight="bold")
f.R(740, 130, 180, 64, fill="#fde2df", stroke=RED, sw=2, name="AC")
for i, (lab, sub) in enumerate((("L", "live"), ("N", "neutral"))):
    px = 785 + 90 * i
    f.C(px, 162, 9, fill="#b0b7c0", stroke="#57606a", sw=1.2, name=f"acp{i}")
    f.T(px, 222, lab, 14, "middle", fill=INK, weight="bold")
    f.T(px, 242, sub, 11, "middle", fill=INK)
f.T(830, 260, "230 VAC - no earth pin", 11, "middle", fill=RED)
f.lines(30, 324, [
    ("Wire by function, not by position: by the labels, O3 runs -,0,+ while J1 runs +,0,-.", RED, "bold"),
    ("Before plugging in, meter each wire end to end so +15 lands on +15 and -15 on -15.", INK),
    ("Limits: +15 V 2.2 A and -15 V 0.8 A in total. Earth the PSU bracket with a ring terminal.", MUTED),
], 12, 20)
done(f, "wiring_psu_outputs.svg", "The two full TF-DP35 outputs and the mains input, with where each pin goes.")

# ---------------- MCP4922 ----------------
G, N = OK, "#8c959f"
f = Fig(640, 340, "MCP4922 pinout")
mcp = [("VDD +5V", G), ("NC", N), ("/CS <-D10", G), ("SCK <-D13", G), ("SDI <-D11", G), ("NC", N), ("NC", N),
       ("/LDAC <-D8", G), ("/SHDN +5V", G), ("VOUTB ->Y", G), ("VREFB +5V", G), ("VSS GND", G),
       ("VREFA +5V", G), ("VOUTA ->X", G)]
ic(f, 260, 80, mcp, "MCP4922-E/P  (DIP-14, top view)", "dual 12-bit DAC - datasheet pinout", status=OK)
f.T(30, 318, "Green = connected, grey = leave unconnected (NC).", 11, fill=MUTED)
done(f, "wiring_mcp4922.svg", "MCP4922 DAC pinout as wired in this project.")

# ---------------- TL084 ----------------
f = Fig(640, 340, "TL084 pinout")
tl = [("OUT1 ->X", G), ("IN1-", G), ("IN1+", G), ("V+ +15V", G), ("IN2+", G), ("IN2-", G), ("OUT2 ->Y", G),
      ("OUT3 VMID", G), ("IN3- =OUT3", G), ("IN3+ 2.5V", G), ("V- -15V", G), ("IN4+ GND", N),
      ("IN4- =OUT4", N), ("OUT4", N)]
ic(f, 260, 80, tl, "TL084CN  (DIP-14, top view)", "quad op-amp - datasheet pinout", status=OK)
f.T(30, 318, "Green = used, grey = spare amplifier 4 (tie off as shown).", 11, fill=MUTED)
done(f, "wiring_tl084.svg", "TL084 op-amp pinout as wired in this project.")

# ---------------- Nano ----------------
f = Fig(640, 500, "Arduino Nano pinout")
NX, NY, NWd = 250, 74, 140
f.T(NX + NWd / 2, 30, "Arduino Nano (top view, USB up)", 13, "middle", weight="bold")
f.R(NX + 45, NY - 26, 50, 26, fill="#c9ced6", stroke="#8c959f", name="usb")
f.T(NX + 70, NY - 9, "USB", 11, "middle", weight="bold")
f.R(NX, NY, NWd, 15 * 24 + 16, fill="#e7f0fb", stroke="#1b5fb8", sw=1.8, name="nano")
left = ["D13", "3V3", "AREF", "A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "5V", "RST", "GND", "VIN"]
right = ["D12", "D11", "D10", "D9", "D8", "D7", "D6", "D5", "D4", "D3", "D2", "GND", "RST", "RX0", "TX1"]
use = {"D13": "SCK", "D11": "MOSI", "D10": "/CS", "D8": "/LDAC", "D5": "laser", "5V": "", "GND": ""}
for i in range(15):
    yy = NY + 20 + 24 * i
    for side, nm in (("L", left[i]), ("R", right[i])):
        used = nm in use
        lab = nm + (" " + use[nm] if used and use[nm] else "")
        col, wt = (G, "bold") if used else (N, "normal")
        if side == "L":
            f.C(NX + 14, yy, 5, fill="#d4a017", stroke="#8a6a0a", sw=1, name=f"nl{i}")
            f.T(NX - 8, yy + 4, lab, 12, "end", fill=col, weight=wt)
        else:
            f.C(NX + NWd - 14, yy, 5, fill="#d4a017", stroke="#8a6a0a", sw=1, name=f"nr{i}")
            f.T(NX + NWd + 8, yy + 4, lab, 12, fill=col, weight=wt)
f.T(30, 484, "Green = used. Clone boards differ: trust the names printed on your board.", 11, fill=MUTED)
done(f, "wiring_nano.svg", "Arduino Nano header with the pins this project uses.")

bad = 0
for k, v in results.items():
    print(f"{k}: {len(v)} problems")
    for p in v:
        print("   ", p)
    bad += len(v)
sys.exit(1 if bad else 0)
