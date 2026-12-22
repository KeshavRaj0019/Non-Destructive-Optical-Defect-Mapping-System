# Galvo Scanner - Setup Guide

Laptop -> Arduino Nano -> MCP4922 DAC -> TL084 level shifter -> galvo driver -> X/Y galvos.
The laptop sends coordinates and patterns over USB. The Nano stores and replays them.
The "interface board" is the small board you build: Nano + MCP4922 (+ TL084 later).
Until the TL084 is fitted, the system runs in **direct mode** (section 4).

Read [`docs/README.md`](docs/README.md) first: it links the wiring pinouts, the open pinout
questions, the hardware notes and the photos.

## 1. Project layout

```
galvo_scanner/
├── SETUP.md                     <- this file
├── CLAUDE.md                    <- notes for Claude Code sessions
├── requirements.txt             <- Python dependencies
├── src/galvo.py                 <- laptop control program (serial, patterns, guided calibration)
├── src/plane_cal.py             <- calibration maths (plane mm <-> DAC codes); also runs offline
├── src/raster.py                <- raster scan planner + state machine + result recorder; offline selftest
├── src/gui.py                   <- dark dashboard: pointer, calibrated raster scan, live monitoring (Tkinter)
├── src/gui_cal.py               <- calibration inside the dashboard (Calibrate... button)
├── logs/                        <- written by galvo.py on every run (see logs/README.md)
├── firmware/galvo_nano/
│   └── galvo_nano.ino           <- Arduino Nano firmware
├── data/
│   ├── calibration/             <- cal_<mode>[_<name>].json + points_<mode>[_<name>].csv from 'calibrate'
│   ├── paths/*.csv              <- shapes in mm: x_mm,y_mm[,laser]
│   └── scans/                   <- scan_<date>_<time>.csv written by the GUI raster scan (see scans/README.md)
└── docs/
    ├── README.md                <- start here: what each doc is for
    ├── wiring.html              <- pinout of everything you wire, pin by pin
    ├── open_questions.html      <- what is still unverified + full board diagrams
    ├── hardware/                <- driver_board.md, galvo_motors.md, power_supply.md
    ├── diagrams/                <- SVG pinout diagrams (src/ regenerates them)
    └── photos/                  <- P01-P15 kit photos, indexed in photos/README.md
```

The `.venv/` folder is NOT shared. Every teammate creates their own (step 2).

## 2. Python environment

### Ubuntu / Linux
```bash
cd galvo_scanner
conda deactivate                 # only if your prompt shows (base)
sudo apt install -y python3-venv python3-pip
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

For the dashboard (`src/gui.py`) install Tkinter BEFORE creating the venv and create the venv with the system Python:
`sudo apt install python3-tk` and `/usr/bin/python3 -m venv .venv`. A venv made from a conda or pyenv Python can lack Tkinter
(`No module named tkinter`): `deactivate`, `mv .venv .venv_old`, and rebuild as above.

Serial port permission (once, then log out and back in):
```bash
sudo usermod -aG dialout $USER
```

If `/dev/ttyUSB0` appears and then disappears, `brltty` is grabbing the CH340 chip:
```bash
sudo apt remove brltty
```

### Windows
```
cd galvo_scanner
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
The port will be `COM3`, `COM5`, etc. (run `python src/galvo.py ports`).
Clone Nanos need the CH340 driver.

### macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
The port looks like `/dev/cu.usbserial-XXXX` or `/dev/cu.wchusbserial-XXXX`.

## 3. Flash the Arduino Nano

### Option A - arduino-cli (Linux)
```bash
curl -fsSL https://raw.githubusercontent.com/arduino/arduino-cli/master/install.sh | BINDIR=~/.local/bin sh
arduino-cli core update-index
arduino-cli core install arduino:avr
arduino-cli compile --fqbn arduino:avr:nano firmware/galvo_nano
arduino-cli upload  --fqbn arduino:avr:nano -p /dev/ttyUSB0 firmware/galvo_nano
```
If the upload fails with "not in sync", the Nano is a clone with the old bootloader. Use
`--fqbn arduino:avr:nano:cpu=atmega328old` for both compile and upload.

### Option B - Arduino IDE 2 (any OS)
Open `firmware/galvo_nano/galvo_nano.ino`.
Select Board: **Arduino Nano**. For clones, select Processor: **ATmega328P (Old Bootloader)**.
Then pick the port and click Upload.

Quick test: open Serial Monitor at **115200 baud** with **Newline** line ending.
After reset you should see `ok galvo ready`. Type `?` and press Enter.

## 4. Interface board wiring (Nano -> MCP4922 -> TL084 -> driver)

### Parts
| Qty | Part | Purpose |
|---|---|---|
| 1 | Arduino Nano (ATmega328P) | USB serial, pattern playback, SPI master |
| 1 | MCP4922-E/P (DIP-14) | Dual 12-bit DAC, 0-5 V |
| 1 | TL084CN (DIP-14) (TL074 also fine) | Level shift to +/-5 V, 2.5 V reference buffer |
| 6 | 10 kohm 1% | 4 amplifier inputs + 2 for the mid-reference divider |
| 4 | 20 kohm 1% (or 2x 10k in series) | Gain resistors |
| 2 | 100 ohm | Output series resistors |
| 4 | 100 nF ceramic | Decoupling |
| 2 | 10 uF / 25 V electrolytic | +/-15 V bulk decoupling at TL084 |

### Nano <-> MCP4922
MCP4922 pins: 1 VDD, 2 NC, 3 /CS, 4 SCK, 5 SDI, 6 NC, 7 NC, 8 /LDAC, 9 /SHDN, 10 VOUTB, 11 VREFB, 12 VSS, 13 VREFA, 14 VOUTA

| Nano | MCP4922 | Signal |
|---|---|---|
| 5V | 1, 9, 11, 13 | VDD, /SHDN, VREFB, VREFA (100 nF at pin 1) |
| GND | 12 | VSS |
| D10 | 3 | /CS |
| D13 | 4 | SCK |
| D11 | 5 | SDI (MOSI) |
| D8 | 8 | /LDAC |
| D5 | - | Optional laser TTL output |

### TL084 level shifter: Vout = 2 x (Vdac - 2.5 V)
TL084 pins: 1 OUT1, 2 IN1-, 3 IN1+, 4 V+, 5 IN2+, 6 IN2-, 7 OUT2, 8 OUT3, 9 IN3-, 10 IN3+, 11 V-, 12 IN4+, 13 IN4-, 14 OUT4

| Block | Wiring |
|---|---|
| Power | Pin 4 -> +15 V, pin 11 -> -15 V. 100 nF + 10 uF from each to GND. |
| 2.5 V ref (amp 3) | Nano 5V -> 10k -> pin 10 -> 10k -> GND; 100 nF pin 10 -> GND; pin 9 tied to pin 8. Pin 8 = VMID. |
| X (amp 1) | VOUTA -> 10k -> pin 3; pin 3 -> 20k -> GND; VMID -> 10k -> pin 2; pin 2 -> 20k -> pin 1; pin 1 -> 100 ohm -> driver X+ |
| Y (amp 2) | VOUTB -> 10k -> pin 5; pin 5 -> 20k -> GND; VMID -> 10k -> pin 6; pin 6 -> 20k -> pin 7; pin 7 -> 100 ohm -> driver Y+ |
| Unused amp 4 | Pin 12 -> GND; pin 13 tied to pin 14 |
| Driver | X- and Y- -> GND; driver signal GND -> GND |

Grounding: PSU 0 V, driver signal GND, TL084 GND and Nano GND meet at ONE point.
Use shielded cable to the driver, with the shield grounded at the interface end only.

### Temporary: direct mode (no TL084)
Until the TL084 is fitted, the DAC can drive the driver directly. The driver accepts -5..+5 V and the
DAC gives 0..5 V, so each mirror moves only one way from centre (one quadrant of the field).

| From | To |
|---|---|
| MCP4922 pin 14 (VOUTA) | 100 ohm (optional) -> driver J2 X (front pin) |
| MCP4922 pin 10 (VOUTB) | 100 ohm (optional) -> driver J2 Y (back pin) |
| Nano GND | driver J2 G (middle pin) |

The firmware must be built with `#define DIRECT_DRIVE 1` (the current default in `galvo_nano.ino`):
code 0 = 0 V = centre, so the mirrors also sit at centre while the Nano boots. `galvo.py` reads the
mode from the Nano and prints it. When the TL084 goes in, set `DIRECT_DRIVE 0`, re-flash, and
recalibrate: `galvo.py` refuses to use a `cal.json` made in the other mode.
J4 (white, horizontal, right in front of the red J1, toward the trimpots) is the driver's position OUTPUT. Never wire to it.

## 5. First power-up (do these in order)

0. **Meter checks, power off:** driver J1 outer pins and J2 order, as in
   `docs/open_questions.html` (U3, U4). J1 middle = 0 V is already measured.
1. **PSU alone:** about -15 / 0 / +15 V on O3 (and O6 once the TL084 is used). Only O3 and O6
   have all three pins.
2. **Interface only** (driver signal cable unplugged): flash firmware, then send `P 0 0`,
   `P 4095 4095`, `P 2048 2048`.
   - Direct mode: MCP4922 pins 14 and 10 should read about 0 V, 5 V, 2.5 V.
   - With TL084 (PSU on for it): TL084 pins 1 and 7 should read about -5 V, +5 V, 0 V.
   
   Optional before this: driver alone with J2 X and Y jumpered to G: mirrors still and silent.
3. **Driver, no laser:** power off, connect the signal cable. Power on in this order:
   Nano USB first, then PSU mains. Run `status`. The mirrors should be still and silent.
4. **Small pattern:** `pattern circle --size 0.2 --pps 5000`. Listen for squealing and
   check galvo temperature after one minute.
5. **Laser:** only now, with eyewear and a beam stop. Then calibrate.

Power down in reverse: PSU mains off first, then USB.

## 6. Using the program

`python src/galvo.py /dev/ttyUSB0 move [--laser]`: type `X Y` in mm to move, `h` = centre, `q` = quit.

Activate the venv first (`source .venv/bin/activate`), and run from the project root.
Every run (except `ports`) is logged: `logs/run_index.csv` gets one summary row and
`logs/runs/<date>/` gets the full log with all serial traffic, warnings and errors.
The program prints the log's path when it finishes.

```bash
python src/galvo.py ports                                    # list serial ports
python src/galvo.py /dev/ttyUSB0 status
python src/galvo.py /dev/ttyUSB0 goto 3000 2048 --laser      # raw DAC codes 0..4095
python src/galvo.py /dev/ttyUSB0 pattern circle --size 0.3 --pps 8000
python src/galvo.py /dev/ttyUSB0 pattern square --size 0.3
python src/galvo.py /dev/ttyUSB0 pattern lissajous --size 0.3
python src/galvo.py /dev/ttyUSB0 pattern raster --size 0.3
python src/galvo.py /dev/ttyUSB0 calibrate --grid 3 --side-mm 100 --laser   # marks on the plane (section 7)
python src/galvo.py /dev/ttyUSB0 point 25 -10 --laser        # plane mm, needs calibration
python src/galvo.py /dev/ttyUSB0 outline --laser             # trace the calibrated square + centre cross
python src/galvo.py /dev/ttyUSB0 path data/paths/example_square.csv --pps 6000
```

Options: `--size 0..1`, `--pps 100..20000`, `--invert-x`, `--invert-y`, `--cal FILE`, `--name SETUP`,
`--grid N`, `--side-mm L`, `--model auto|poly2|homography|poly3` (the last four for `calibrate`).
**The laser stays off in every action unless you pass `--laser`** (patterns and paths included).
Patterns are limited to 300 points (Nano memory).

### Dashboard and raster scan (`src/gui.py`)

```bash
python src/gui.py demo                       # preview with NO hardware and no serial port
python src/gui.py /dev/ttyUSB0 [--name X] [--range MM] [--laser]
python src/raster.py selftest                # offline check of the scan planner
```
Needs `python3-tk` (`sudo apt install python3-tk`) and a calibration for the Nano's DAC mode.
- Grid: 4 x 4 major cells of 10 minor cells each, spanning the calibrated square (or `--range`).
- Spot: small dot with a ring; a trail of the last moments fades out (sliders: spot size, trail length).
- Position panel: X / Y in mm and the DAC codes of the last move the Nano acknowledged. This is the calibrated
  position (open loop), not a measurement; its accuracy is the calibration's fit error (shown in the panel).
  Driver J4 feedback is not wired yet. Twice a second the GUI asks the Nano (`?`) and flags a mismatch.
- Raster scan: area (default = calibrated square), pitch, dwell, serpentine. The laptop sends one calibrated
  point at a time (`P`), waits the dwell (minimum 20 ms), and moves on, so every point is a known commanded
  position. Points the scanner cannot reach are dropped (counted in the panel); points outside the calibrated
  square are kept but flagged. Planned points are dim, visited ones turn teal.
- Every scan writes `data/scans/scan_<date>_<time>.csv` (one line per point, written as it goes).
- Keys: arrows nudge 0.1 mm (Shift = 1 mm), Space = pause / resume, Esc = stop the scan and laser off, C = centre.
- Calibrate... (button in the Spot position card, greyed out in `demo` and while a scan runs): a dialog asks for marks per side (3 to 7),
  the side of the square in mm, a set-up name (becomes the file suffix, like `--name`) and the model (auto, poly2, homography, poly3); it says
  whether it creates or REPLACES the file. The grid then shows the marks: done = green, current = ringed with crosshair lines, the rest grey.
  Tick Laser, jog the real spot onto the physical mark (arrows or WASD, + / - change the step, buttons work too) and press Enter or
  Record mark; B or Back goes back one mark. From the third mark on the next position is predicted. After the last mark (or Finish with
  6 or more marks) a table shows the fit error of each model and of each mark; choose Save and use, Back to marks or Discard.
  Saving writes the same `cal_<mode>[_<name>].json` and `points_<mode>[_<name>].csv` as `calibrate`, and the dashboard switches to the new
  calibration (grid size, scan area, spot). Until then the old calibration stays in use. Esc only switches the laser off; Abort discards
  the marks after asking. Under a new name, start the dashboard next time with `--name <name>`.
- Laser: off unless the GUI was started with `--laser` AND the tick box is on; starting a scan with the laser on
  asks for confirmation. A scan that ends, is stopped, or fails always sends `L 0`; closing the window homes the mirrors.

## 7. Calibration (target plane, at any orientation)

Goal: after one calibration, `point X Y` puts the spot at X, Y mm on the plane, whatever the plane's tilt.

1. Fix the scanner and the plane in their final positions. Mark a grid of points on the plane (graph paper
   works well): 3x3, on a square of side `--side-mm` (default 100). The centre of the square is `0 0`,
   X to the right, Y up. In direct mode only codes above the mirror's neutral position are reachable, so
   aim the scanner so that the whole square lies on that side.
2. Run `python src/galvo.py /dev/ttyUSB0 calibrate --grid 3 --side-mm 100 --laser` (laser at the lowest power
   that shows the spot, eyewear on, beam stop behind the plane). The program names each mark in turn
   (serpentine from the top-left). Jog the spot onto it with `w/a/s/d` + Enter (`+` / `-` change the step,
   `g X Y` jumps to DAC codes, `b` goes back one mark) and press `r`. From the third mark on, the program
   predicts where the next mark is, so you only fine-tune.
3. It then fits the models, prints their fit error and leave-one-out error in mm plus the error at every mark,
   and saves the best one by leave-one-out (or the one named with `--model`):
   - `data/calibration/cal_<mode>[_<name>].json`: what `point`, `outline` and `path` use.
   - `data/calibration/points_<mode>[_<name>].csv`: the raw marks. Refit without the hardware with
     `python src/plane_cal.py fit data/calibration/points_direct.csv`.
   Direct-mode and shift-mode files sit side by side; the program picks the one that matches the Nano.
4. Check it: `outline --laser` traces the calibrated square and a centre cross, so the spot should run along
   your marks. `point 25 -10 --laser` goes to any X, Y inside the square (a warning appears outside it).
5. Redo the calibration whenever the scanner, the laser or the plane moves. `--name tilt1` keeps several
   plane set-ups side by side (pass the same `--name` to `point`, `outline` and `path`).
6. Precision: in simulation (two mirrors 12 mm apart, plane at 300 mm, 100 mm square) a 3x3 grid with the
   2nd-order model lands within a few tenths of a millimetre; a 5x5 grid (`--grid 5`) allows the 3rd-order
   model and roughly halves that. The limit in practice is how exactly the spot is put on each mark.
   Run `python src/plane_cal.py selftest` to see the simulation.
7. The same calibration can be run from the dashboard (Calibrate... button, section 6) instead of the terminal.

## 8. Serial protocol (115200 baud, one command per line)

| Command | Action |
|---|---|
| `P x y [l]` | Stop pattern, ramp to (x,y), laser l=0/1 on arrival |
| `L l` | Laser on/off (only when no pattern is running) |
| `C` | Clear pattern buffer |
| `A x y [l]` | Append point |
| `R pps` | Run pattern at pps (100..20000) |
| `S` | Stop, laser off, hold position |
| `H` | Stop, laser off, centre |
| `?` | Status: `ok run= n= x= y= mode=direct|shift` |

Every command answers `ok...` or `err...`. Coordinates are 0..4095. Centre is 2048 with the TL084
(`mode=shift`) and 0 in direct mode (`mode=direct`). The ready line after reset is
`ok galvo ready mode=...`.

## 9. Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `Permission denied: /dev/ttyUSB0` | Add yourself to `dialout`, then log out and back in |
| Port vanishes after plugging in | `sudo apt remove brltty` |
| `No 'ready' from Nano` | Wrong port, firmware not flashed, or charge-only USB cable |
| Upload "not in sync" | Use the `atmega328old` board option |
| Mirrors slam to one side at power-up | PSU was switched on before the Nano. Follow the power order. |
| Axis moves the wrong way | Use `--invert-x` / `--invert-y`, or swap X+/X- |
| Squeal, buzz, hot galvo | Oscillation or over-driving. Power off, reduce size/pps, check trimpots. |
| Corners rounded at high pps | Normal for 20K galvos. Lower pps or add corner dwell points. |
| `point` gives offset positions | Recalibrate for the current setup |
| `No module named tkinter` | `sudo apt install python3-tk`; if it persists the `.venv` was made from a Python without Tkinter: rebuild it (section 2) |
| Calibrate... button is greyed out | Dashboard is in `demo` mode, or a scan or calibration is already running |

## 10. Safety summary

- Laser: off unless `--laser` is given. Eyewear for your wavelength, beam below eye level, matte beam stop.
  A stationary beam (`point`/`goto` with laser) is the most hazardous mode.
- PSU: open-frame, 230 VAC and ~325 VDC on the primary side. C1 stays charged
  after unplugging. Keep it enclosed and earthed.
- Never plug or unplug galvo connectors with power on. Check +/-15 V polarity on every lead.
- Start every new pattern at `--size 0.2`.
- Full details are in the three hardware READMEs.
