# Galvo Scanner

Part of the Non-Destructive Optical Defect Mapping System (IIT Delhi Physics; authors M. Sriraman and D. S. Keshav Raj; see `README.md`). This repo holds the probe-beam scanner: it steers a probe laser over the sample face so the surface motion of an acoustic wave can be imaged (laser-ultrasound wavefield imaging) and defects located.

Laptop -> Arduino Nano -> MCP4922 DAC -> TL084 level shifter (+/-5 V) -> galvo driver board -> X/Y galvo mirrors.
The TL084 is in hand but not fitted yet (19 Dec 2026): the project runs in direct mode (DAC straight to the driver, one quadrant) for most of the experiment; the four-quadrant code paths are kept side by side. "Interface board" = the user's own board (Nano + MCP4922, + TL084 later); keep that name in all docs.
The laptop sends coordinates/patterns over USB serial; the Nano stores up to 300 points and replays them from a timer ISR.
`SETUP.md` is the full human guide (wiring, power-up, calibration, protocol, troubleshooting). Read it before changing anything it covers; do not duplicate it here.

## Handoff: read this first in a new Claude session or account
- This file is the only memory that travels with the repo. Read it fully, then open `SETUP.md` and other files only by section (see the next section).
- The user may have to switch Claude accounts without warning, so this file must always hold the latest state: see "Session rules".
- Where things stand: "Current status". What the user expects of you: "Session rules". What was decided and measured: "Hardware and project history".
- Do not start the next step before the user confirms the current one worked. Do not open the serial port, flash the Nano or switch the laser on without their go-ahead.

## Read as little as possible (the user is on a limited plan)
This file should be enough to start. Open more only when the task needs it, and only the part needed:
- `SETUP.md` (11 KB): open by section. 1 layout, 2 venv, 3 flash, 4 interface board wiring + pin table + direct mode, 5 power-up, 6 using the program, 7 calibration, 8 protocol, 9 troubleshooting, 10 safety. Use `grep -n "^## " SETUP.md` and read one section with offset/limit.
- `src/galvo.py` (24 KB): grep for the class or function (`RunLog`, `Galvo`, `calibrate_plane`, `outline_points`, `gate`, `main`, `run_action`) instead of reading it whole. `src/plane_cal.py` (20 KB): grep for `PlaneCalibration`, `_fit_homography`, `_fit_poly`, `grid_points`, `SimScanner`, `selftest`.
- Do NOT open photos (`docs/photos/*.jpeg`, the most expensive files to read), SVGs or the `.html` pages unless the task is about them; the facts in them are summarised below and in `docs/hardware/*.md` (3-4 KB each). `build_board.py` (22 KB) only when editing board diagrams.
- Hardware facts settled so far (17 Dec 2026), so you don't need to look them up:
  - Nano -> MCP4922: D10 -> pin 3 /CS, D13 -> pin 4 SCK, D11 -> pin 5 SDI, D8 -> pin 8 /LDAC; pins 1 VDD, 9 /SHDN, 11 VREFB, 13 VREFA -> Nano 5V (+100 nF, 10 uF suggested); pin 12 VSS -> GND. D5 = laser TTL. A4/A5 (I2C) unused.
  - Direct mode: pin 14 VOUTA -> [100R optional] -> driver J2 X (front pin); pin 10 VOUTB -> J2 Y (back pin); GND -> J2 G (middle). PSU feeds only driver J1 (via O3).
  - With TL084 (later): each channel Vout = 2 x (Vdac - 2.5 V), 10k/20k difference amp, VMID from 10k/10k divider buffered by U2C, +/-15 V from PSU O6 to pins 4/11. Full drawing: `docs/diagrams/interface_tl084.svg`.
  - Driver: J1 = +15 / 0V / -15 power in; J2 = Y / G / X signal in (seller's order, unverified); J4 = PY / G / PX position OUTPUT (~1k), never wire to it or to Nano analog pins. J1 middle = J4 G measured.
  - MCP4922 is powered from the Nano 5V on purpose (decided 17 Dec): fine for now; size scales with USB voltage, calibration absorbs it. A precision VREF (LM4040/MCP1501 4.096 V) is a later option only if drift or noise shows.
  - Free Nano pins: D2, D3, D4, D6, D7, D9, D12, A0-A3, A6, A7 (A4/A5 kept for a possible I2C converter). Used: D0/D1 USB, D5 laser, D8 /LDAC, D10 /CS, D11 SDI, D13 SCK.

## Layout
- `src/galvo.py` - the laptop CLI (status, goto, pattern, calibrate, point, move, outline, path). `Galvo` = serial; `calibrate_plane` = guided 3x3 (or NxN) calibration; `gate()` keeps the laser off unless `--laser`.
- `src/plane_cal.py` - pure maths, numpy only, no serial: `PlaneCalibration` (models poly2, homography, poly3; plane mm <-> DAC codes; save/load), `grid_points`, offline CLI (`fit`, `eval`, `selftest`) and `SimScanner`, a ray-traced simulated scanner used by the self-test. The GUI will import it.
- `src/raster.py` - pure Python, no serial, no Tk: `plan_scan` (area, pitch -> ordered calibrated points, drops unreachable ones), `RasterScan` (state machine: start / pause / resume / abort / poll, ETA), `ScanRecorder` (CSV), offline `selftest`.
- `src/gui.py` - Tkinter dark dashboard (`App`, `DemoGalvo`): click/drag pointer, calibrated raster scan, live position panel, fading trail, X/Y strip chart, Nano readback check, and a Calibrate... button. `python src/gui.py demo` runs with no serial port and no run log (Calibrate is disabled there).
- `src/gui_cal.py` - calibration inside the dashboard (22 Dec): `ask_params` (dialog: marks per side, side mm, set-up name, model), `CalSession` (marks drawn on the grid, jog the spot, record / back / finish / abort, result table, Save and use). Writes the same `cal_*.json` / `points_*.csv` as `galvo.py calibrate`; nothing is saved until Save and use. Grep for `CalSession` or `ask_params` instead of reading it whole.
- `data/scans/scan_<date>_<time>.csv` - one line per commanded scan point (index,row,col,time_s,X_mm,Y_mm,code_x,code_y,laser), written by the GUI; see `data/scans/README.md`.
- `firmware/galvo_nano/galvo_nano.ino` - Nano firmware. Single file, direct-port SPI to the MCP4922, Timer1 ISR plays the pattern.
- `data/paths/*.csv` - shapes in mm (`x_mm,y_mm[,laser]`). `data/calibration/cal_<mode>[_<name>].json` (model) and `points_<mode>[_<name>].csv` (raw marks) are created by `calibrate`; direct-mode and shift-mode files sit side by side, each is specific to one DAC mode and one physical plane set-up.
- `docs/README.md` - index of all docs. `docs/wiring.html` = every pin the user wires; `docs/open_questions.html` = unverified pinout items U1-U19 + full board diagrams; `docs/hardware/{driver_board,galvo_motors,power_supply}.md`; `docs/photos/P01-P15` indexed in `docs/photos/README.md` (refer to photos by P-number).
- `docs/diagrams/*.svg` are generated: edit `docs/diagrams/src/build_interface.py` / `build_wiring.py` / `build_board.py` (shared helpers + overlap checker in `svgkit.py`), then run them; they exit non-zero on any text overlap.
- `logs/` - written by `galvo.py`: `run_index.csv` (one row per run, tracked) and `runs/<date>/*.log` (full serial log, gitignored). See `logs/README.md`.
- `.venv/` is local and untracked. Each user creates their own.

## Commands
```bash
source .venv/bin/activate                      # run everything from the project root
python src/galvo.py ports
python src/galvo.py /dev/ttyUSB0 status
python src/galvo.py /dev/ttyUSB0 pattern circle --size 0.2 --pps 5000
python src/galvo.py /dev/ttyUSB0 calibrate --grid 3 --side-mm 100 --laser      # guided marks on the plane
python src/galvo.py /dev/ttyUSB0 point 25 -10 --laser                           # plane mm, uses the calibration
python src/galvo.py /dev/ttyUSB0 outline --laser                                # trace the calibrated square
python src/galvo.py /dev/ttyUSB0 move [--laser]                                # type X Y in mm repeatedly, h = centre, q = quit
python src/plane_cal.py fit data/calibration/points_direct.csv                  # refit offline, no hardware
python src/plane_cal.py selftest                                                # simulated scanner check
python src/raster.py selftest                                                   # raster planner check, no hardware
python src/gui.py demo                                                          # dashboard with a simulated scanner, no serial port
python src/gui.py /dev/ttyUSB0 [--name X] [--range MM] [--laser]                # dashboard on the hardware
arduino-cli compile --fqbn arduino:avr:nano firmware/galvo_nano          # use :cpu=atmega328old for clone boards
arduino-cli upload  --fqbn arduino:avr:nano -p /dev/ttyUSB0 firmware/galvo_nano
python -m py_compile src/*.py                  # static check; with the offline selftests above (plane_cal, raster) these are the only checks, there are no hardware tests
```
Compile without hardware is fine. Anything that opens the serial port, uploads firmware or turns the laser on needs the user's explicit go-ahead, because it moves real mirrors / emits light.

## Serial protocol (115200 baud, newline-terminated, every command answers `ok...` or `err...`)
`P x y [l]`, `L l`, `C`, `A x y [l]`, `R pps`, `S`, `H`, `?`. Coordinates 0..4095. Centre depends on `DIRECT_DRIVE` in the firmware: 1 = no TL084, DAC straight to the driver, centre code 0, one quadrant only (current setting, since 17 Dec 2026); 0 = with TL084, centre code 2048. The ready line and `?` report `mode=direct|shift`; `galvo.py` reads it, and `cal.json` stores the mode it was made in. If you change the protocol, change `galvo_nano.ino`, `galvo.py` and the table in `SETUP.md` together.

## Hard constraints (hardware safety)
- Power order: Nano USB first, then PSU mains. Power down in reverse. With the TL084 fitted, a DAC at 0 V = -5 V slams the mirrors to one end (in direct mode 0 V is centre).
- New patterns start at `--size 0.2`. Never raise default size/pps or add sharp, fast patterns without saying so; coils overheat.
- Laser: stationary beam (`goto`/`point` with `--laser`) is the most dangerous mode. Every action keeps the laser off unless `--laser` is given: pattern, path and outline flags go through `gate()` (fixed 19 Dec 2026: before that, `pattern`/`path` sent laser flag 1 regardless, and `calibrate` switched the laser on by itself). Keep the laser off by default in any new code path, and make every exit path call `H`/`S` (the `finally` in `main()` does this today; keep it).
- PSU limit: +15 V 2.2 A, -15 V 0.8 A. Do not touch the driver trimpots (factory tuned).
- Grounding and mains safety: the PSU (TF-DP35) is an unbranded isolated switch-mode supply on a 2-pin mains cord, so its output floats. PSU 0 V, driver G, TL084 ground and Nano GND meet at ONE star point; never add a second earth tie (oscilloscope ground clip, metal laser body). Before the first PSU power-up with the new board, do an isolation check with the PSU unplugged: resistance from each mains input terminal to the output 0 V and to each output rail must read open. Run the laptop on battery for the first tests; a USB isolator between laptop and Nano is optional. Never touch the PSU primary side while plugged in (230 VAC, about 325 VDC). A reversed +/-15 V lead destroys op-amps instantly (it already happened once on a power lead, 18 Dec, with no lasting damage): meter every new lead.
- Firmware RAM: 1449 of 2048 bytes already used (70%), pattern buffer is 300 points. Check the `Global variables use ...` line after every firmware edit; do not grow buffers without freeing memory elsewhere.

## Conventions
- Python 3, numpy + pyserial only (`requirements.txt`; the GUI uses Tkinter from the standard library: `sudo apt install python3-tk`, and the `.venv` must be made from a Python that has it; on 22 Dec the user's `.venv` had none and was rebuilt with `/usr/bin/python3 -m venv .venv`). `galvo.py` is the only CLI; pure maths goes in `plane_cal.py` (no serial) so the GUI and offline tools can import it.
- Firmware uses direct port manipulation and `F()` strings; keep ISR work minimal (it must finish well inside one 50 us period at 20 kpps).
- ASCII only in files and docs.
- Unverified hardware facts: orange (assumed/seller) or red (unknown) in diagrams, listed in `docs/open_questions.html`. Turn them green only when the user confirms with a meter or a readable photo, and update the open-questions row, the diagram script and the hardware note together.
- Driver J4 is the position OUTPUT, right in front of J1 (toward the trimpots). Never wire to it, and never to a Nano analog pin, until its voltage range has been measured with a meter; the planned wiring (roadmap step D) goes through a resistor network with clamp diodes, never straight to the pin.

## Keeping the repo organised (user rule, 17 Dec 2026: applies to every change)
- Every file has a home: code in `src/` and `firmware/`, run data in `data/`, run logs in `logs/`, docs in `docs/` (pages at the top, `hardware/`, `diagrams/` + `diagrams/src/`, `photos/`). Nothing loose in the repo root beyond `SETUP.md`, `CLAUDE.md`, `requirements.txt`, `.gitignore`.
- No scratch files, test outputs, renders, `__pycache__` or ad-hoc logs in the repo. Do throwaway work in the session scratchpad and delete caches after running scripts.
- New kind of file: put it in the matching folder; if none fits, create a clearly named folder with a short README, and add it to the layout in `SETUP.md` section 1 and `docs/README.md`.
- When something is superseded, remove it (after checking a copy exists elsewhere while the repo has no commits) and fix every reference. Check links still resolve.
- Run logging: `galvo.py` logs every hardware run (all serial traffic, warnings, errors) to `logs/runs/<date>/` and one summary row to `logs/run_index.csv`. Any new action or script that talks to the hardware must log through `RunLog` the same way, and every new failure path must call `log.error` / `log.warn`. When looking into a problem, read `logs/run_index.csv` and the matching log first.

## Session rules (from the user)
- Keep this file current at all times: whenever new context appears (a decision, a measurement, an answer or result from the user, a change of plan), end that reply with ONE pasteable terminal command that updates this file (replace a section by its heading, append dated lines, back up first). Paste the command in the chat only: do NOT attach the file or show a download card for CLAUDE.md (the user objected on 20 Dec). The user may have to switch Claude accounts suddenly, and this file is then the only thing that carries the context over.
- End every reply with the current plan (overall workflow, current step, done, open items) and keep it up to date.
- On multi-step work, remind the user of the overall workflow and the current step; do not jump ahead.
- Give every code change as a bash script the user can run in the repo (back up first, check the base, patch, syntax-check, run the offline self-test) and update this file in the same script, at every step. Prefer commands pasted in the chat over downloadable files for small changes (a download was missed on 19-20 Dec); do not attach files unless the user asks.
- When asking the user to run a command, explain under it what it does and what output to expect.
- In chat, put formulas in display LaTeX blocks, and use full component names (capacitor, not cap).
- After editing a document or file, give the full updated file, not just the changed parts.

## Current status (replace this section at every update; last updated 2026-12-22)
- Ran on the hardware on 21 Dec (`logs/run_index.csv`: 5 `calibrate`, 3 `outline`, 1 `move`, 10 `gui` runs, 0 errors, 4 warnings in total; scan files in `data/scans/`, the one checked had laser=off). The dashboard is therefore in use. The spot it shows is the calibrated position of the last acknowledged DAC code (open loop), not a measurement.
- Latest saved calibration (`data/calibration/cal_direct.json`, created 21 Dec 17:13): poly2, 3x3 marks on a 20 mm square (-10..10 mm), fit 0.132 mm rms (worst 0.218), leave-one-out 0.44 mm. It replaced the 14:48 one (0.134 / 0.215 / 0.403). The outline looked right by eye; no numeric precision test yet.
- 22 Dec: calibration inside the dashboard added (`src/gui_cal.py` + hooks in `src/gui.py`); the user reports it works (after rebuilding the `.venv` with Tkinter).
- Decision 22 Dec: the user concluded the go-to-coordinates part (`move`, dashboard pointer) without measuring precision at non-mark points and moved on to the GUI.
- Direct-mode reach from the 14:48 calibration (recompute from the current file): X -17.0..+17.6 mm, Y -21.3..+16.3 mm along the axes. More range or all four quadrants needs a new set-up or the TL084.
- Next: the user chooses (candidates: measure precision, TL084 / four quadrants, signal acquisition and analysis). Still open: precision at non-calibration points (step 2), distance to the plane, laser power class and wavelength, whether marks 5 and 9 were aimed by eye, GitHub G2 identity counts and project account ID, teammate's GitHub username (ask the user whether these last items still matter).

## Roadmap (user goals, 19 Dec 2026): one step at a time, direct mode for most of the experiment
Phase 1, direct mode (current):
1. Plane calibration: code installed on the user's repo (20 Dec); run on the hardware on 21 Dec (5 `calibrate` runs). A 3x3 grid of marks (50 mm apart on a 100 mm square) on a plane at any orientation; the user jogs the spot onto each mark (w/a/s/d + Enter, +/- step, r = record, b = back, g X Y, q = finish with 6+, x = abort) and never types coordinates; raw marks and the fitted model are stored per DAC mode and per plane set-up `--name` (for example `--name tilt30`); `point`, `outline`, `path` use it. Before the first run: laser mounted and aligned onto both mirrors, eyewear, beam stop, lowest power; marks drawn and checked with a ruler; distance and square size chosen so the whole square is reachable (see "Distance and reach" in the history).
2. (DEFERRED by the user on 22 Dec, not done yet) Verify precision: go to arbitrary X, Y inside the square (outline, test points), measure the error against the marks, and state the precision in mm. Consider `--grid 5` (3rd-order model) if 3x3 is not precise enough.
3. GUI (`src/gui.py`, Tkinter): a square boundary with a pointer in the middle; clicking or dragging moves the beam to that plane coordinate through the saved calibration (laser off unless ticked). Only after step 2 is verified (the user went ahead without it: dashboard built and used 21 Dec, calibration inside it 22 Dec).
Phase 2, parked until the driver board is back with the user / four quadrants are wanted:
4. TL084 level shifter (`SETUP.md` section 4, in a DIP socket, plus a 10 kohm pull-up from MCP4922 pin 3 /CS to +5 V; measure PSU O6 pin order U16 and the PSU isolation check first; then `DIRECT_DRIVE 0`, re-flash, calibrate again: it lands in `cal_shift.json`, the direct-mode file stays).
5. Position feedback from driver J4 (PX / PY, never wired yet): first measure J4 with a meter in direct mode (`goto X 0` for X = 1024, 2048, 3072, 4095 on PX; `goto 0 Y` on PY); then per axis 10 kohm from J4 to a node, 10 kohm from the node to +5 V, node to Nano A0 (X) / A1 (Y), 100 nF to GND, two Schottky diodes (node to +5 V and to GND). Maths: V_node = (V_J4 + Vcc) / 2, count = 512 * (1 + g * (code / 2048 - 1)). Then a firmware read command and a `feedback` action.
6. Laser alignment onto both mirrors is a prerequisite of running step 1 with the laser (low power first, eyewear, beam stop).
Phase 3 (planned in `README.md`, not started in this repo): pump laser, interferometer and photodetector, data acquisition synchronised with the scan, analysis and defect identification. Scan CSVs hold only commanded positions, no measured signal yet.

## Hardware and project history (append dated facts here; do not rewrite old ones)
- 20 Dec: step 1 (plane calibration) was applied to the user's repo with the apply script (backup in ~/galvo_backups on their machine); its offline self-test passed there. Not yet run on the hardware.
- Code: firmware compiled on 17 Dec in direct mode (5060 B flash, 1449 B RAM); not re-compiled on 19 Dec (no `arduino-cli` where the repo was reviewed). Step 1 (plane calibration, 19 Dec) is Python only: `plane_cal.py` (new) + `galvo.py`; both pass the offline checks (`python src/plane_cal.py selftest`, a fake-serial end-to-end test of calibrate / point / outline / path / laser gating / direct + shift files) but have NOT run on the hardware yet.
- Hardware progress reported by the user (Nov - Dec 2026):
  - Interface board bench-checked with a multimeter: continuity and short checks, 5 V rails, DAC outputs on MCP4922 pins 14 and 10 correct for `P 0 0`, `P 4095 4095`, `P 2048 2048`, `P 4095 0`, `P 0 4095`. Firmware flashed on `/dev/ttyUSB0`, reports `mode=direct`.
  - PSU (TF-DP35) O3 polarity confirmed: pin marked -12 (left) is negative, middle is G, pin marked 12 (right) is positive; it measures about 15 V although the silkscreen says 12.
  - Driver J1 outer pins confirmed by continuity to the bulk capacitors: J1 = +15 V / 0 V / -15 V left to right (trimpots toward you). J1 middle and J2 middle are the same node (ground).
  - Power lead PSU O3 -> driver J1 built and tested. 18 Dec: first power-up failed because a lead had reversed polarity; fixed, the driver powers up normally and no damage showed.
  - 19 Dec: the user reports the whole galvo hardware setup is done. `logs/run_index.csv` shows 17 real runs that day (12:07 - 12:40: `pattern` square, lissajous, raster at sizes 0.3 - 0.8 and 100 - 4000 pps, direct mode), all status ok, 0 errors, 0 warnings. `--laser` was never used in those runs; the old code still sent laser flag 1 with every pattern point, so a laser wired to D5 would have fired (fixed in step 1).
- Voltage facts (19 Dec): in direct mode the interface board outputs 0 V to about +5 V per axis (MCP4922 referenced to the Nano 5 V rail, no negative voltage). The user confirmed the design target that, with the TL084 fitted, the interface board outputs -5 V to +5 V on both axes (Vout = 2 x (Vdac - 2.5 V): code 0 = -5 V, 2048 = 0 V, 4095 = +5 V). The driver's own input range of -5..+5 V is still the seller's figure and is NOT measured (open question U18; the trimpots set the angle per volt). The repo has no data on the J4 voltage range or scale; similar drivers (Thorlabs, Sintec) list a 1 kohm position output and 0.33 - 0.5 V per degree, which is only a hint, not a measurement of this board.
- Calibration design (step 1): marks on the plane (3x3 default, centre of the square = 0 0) are jogged onto by the user; the program fits poly2 (6 terms, works with 3x3), homography (8 numbers, exact for a flat plane if mirror angle were linear in the code) and poly3 (10 terms, needs 4x4 or more) in code space, prints fit and leave-one-out error in mm per model and per mark, and saves the model with the best leave-one-out error. Leave-one-out is pessimistic on 3x3 (a dropped corner is extrapolated): compare models with it, do not read it as the error inside the square. Simulation (two mirrors 12 mm apart, 20 deg optical span, plane at 300 mm, 100 mm square, tilt 0 - 40 deg): poly2 3x3 0.25 - 0.4 mm rms, poly3 5x5 0.15 - 0.2 mm rms when the spot is aimed on each mark with 0.3 mm error (limit is the aiming, not the model); a plain homography is worse (0.5 - 0.8 mm) because of the finite mirror gap. These are simulation numbers; real precision is to be measured in step 2.
- Precision expectations (simulation, 20 Dec; two mirrors 12 mm apart, 20 deg optical span assumed, plane at 300 mm, 100 mm square, spot aimed on each mark with 0.3 mm error): 3x3 with poly2 gives about 0.25 - 0.4 mm rms (worst point 0.6 - 0.9 mm), including a plane tilted 30 degrees (0.35 mm rms, worst 0.65 - 0.7); 5x5 with poly2 or poly3 gives about 0.15 - 0.25 mm rms (worst 0.5 - 0.6). The aiming of the spot on each mark dominates; also check the printed mark spacing with a ruler (a 0.5 percent scale error is 0.5 mm over 100 mm). One DAC code is about 0.026 mm at 300 mm IF the optical span is 20 deg over 0..4095 (an assumption, not measured). Not modelled: warm-up drift, repeatability, a plane that is not flat. Real precision is to be measured in step 2.
- Distance and reach (20 Dec): the calibration uses no distance; the marks absorb distance and tilt. In direct mode only the side of the mirror neutral position reached by codes above 0 is available, so the largest square is roughly D * tan(theta), theta = the optical angle at code 4095 (unknown; with the assumed 20 deg and D = 300 mm that is about 109 mm, so a 100 mm square at 300 mm is already near the limit; theta = 10 deg would need D of at least about 570 mm for 100 mm). A quick laser-on test to measure the real reach at the intended distance was offered; not yet agreed.
- Hardware parts: Nano, MCP4922 and the TL084 are in hand (19 Dec). No calibration file exists yet.
- Not recorded anywhere yet: the laser (power class, whether it is mounted and aligned onto both mirrors), the plane / target used, whether `SETUP.md` section 5 steps 3-5 were completed in full, the intended distance and square size, and the J2 X / Y order check (U4).
- Git: repo initialised, zero commits, everything untracked. The first hardware test has passed (19 Dec) and the user planned the first commit + push afterwards; do not commit before they ask. Docs were reorganised on 17 Dec; the replaced originals are in `~/Downloads/galvo_scanner.zip` and `~/Downloads/galvo_driver_connector_map.svg`.
- Backlog (technical):
  1. `path` action sends CSV points as-is: no edge interpolation, no corner dwell, and a hard 300-point limit (`outline` uses 176 of 300).
  2. Parked (phase 2): J4 readings, PSU O6 pin order (U16), PSU isolation check, TL084 build, feedback conditioning; after them update `SETUP.md` section 5, `docs/open_questions.html` (U4, U5, U16, U18), `docs/hardware/driver_board.md` and the diagrams.
  3. The open questions for the user are in "Current status".
- 21 Dec: the user checked the outline trace by eye and reports it looks right; no numeric offsets were measured, so the 0.134 mm fit error at the marks is still the only precision figure.
- 21 Dec: added `src/gui.py` (step 3, Tkinter pointer): `python src/gui.py /dev/ttyUSB0 [--name X] [--range MM] [--laser]`. Not yet run on the hardware. The user moved on before numeric precision (step 2) was measured.
- 21 Dec: dashboard + raster scan added (`src/gui.py` replaced, `src/raster.py`, `data/scans/`). Design: the scan is host-driven stop-and-go (one `P` per point, dwell default 50 ms, minimum 20 ms), so the Nano firmware and its 300-point buffer are untouched. Position display is open loop until driver J4 feedback exists (roadmap step 5). Safety: laser off unless `--laser` and the tick box; a scan with laser on asks for confirmation; Esc, scan end, abort and errors send `L 0`; window close / crash homes via `g.close()`. Not yet run on the hardware.
- 22 Dec corrections to older lines in this file: git is no longer empty (8+ commits by the user, remote `origin` = git@github.com:KeshavRaj0019/Non-Destructive-Optical-Defect-Mapping-System.git; commits and pushes are the user's own, do not make them unasked); calibration files exist (`cal_direct.json`, `points_direct.csv`); "NOT yet run on the hardware" no longer holds for calibration, `outline`, `move`, the dashboard and the raster scan. `README.md` and `SETUP.md` were brought up to date on 22 Dec (status table, layout with `gui_cal.py`, Calibrate button, Tkinter venv note, troubleshooting rows).
- 21 Dec (from the run log): the same day had 5 calibrations, outlines, a `move` session and 10 dashboard sessions; the calibration was redone at least once (latest 17:13).
- 22 Dec: calibration in the dashboard. Safety: nothing is saved until Save and use (the old calibration stays in use while calibrating); Esc only switches the laser off, Abort discards (asks first); finish, abort and discard send `L 0`; Calibrate is disabled in demo so the real files cannot be overwritten; the set-up name field gives a separate file (`--name` to load it next time).
- 22 Dec: README.md status table + layout and SETUP.md (layout, section 2 Tkinter note, section 6 Calibrate button, section 7 step 7, troubleshooting) updated.
