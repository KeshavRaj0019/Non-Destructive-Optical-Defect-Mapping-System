# Non-Destructive Optical Defect Mapping System

A non-contact, non-destructive way to locate defects (cracks, voids, inclusions) in a solid sample by **imaging the acoustic wave that travels through it**.

A high-power pulsed laser launches a shock at one point on one face of the sample. A scanned interferometric probe beam then records the surface motion on the opposite face, at every point and at every instant after the shock. The result is a video of the acoustic wave crossing the sample, in which defects show up as disturbances of an otherwise regular wavefront.

> Physics Department, IIT Delhi. Authors: M. Sriraman and D. S. Keshav Raj.

## Project status

This repository currently holds the **probe-beam scanner**: the galvo mirror hardware, its firmware and the laptop control software. The rest of the system is planned, not yet in the repo.

| Part | Status |
|---|---|
| Galvo scanner hardware (Nano + MCP4922 DAC + galvo driver + X/Y mirrors) | Built, running in *direct mode* (one quadrant) |
| Firmware and laptop control (`galvo.py`) | Working: patterns, paths, point-to-point moves, logging |
| Plane calibration (mm on the sample plane to DAC codes) | Done and run on the real hardware (21 Dec 2026): 3x3 marks on a 20 mm square, fit error about 0.13 mm rms at the marks. Accuracy between the marks is not yet measured |
| Dashboard (`src/gui.py`): pointer, calibrated raster scan, live position, calibration from inside the GUI | In use on the hardware. The position shown is the commanded, calibrated position (open loop), not a measurement |
| TL084 level shifter (four-quadrant scanning) | Part in hand, not fitted yet |
| Pump laser, interferometer, photodetector, data acquisition | Planned |
| Analysis pipeline and defect identification | Planned (see below) |

## How the method works

1. **Generate.** A pulsed pump laser focused on one face produces an acoustic shock.
2. **Detect.** A continuous probe laser is split 50/50. One beam goes straight to a photodetector (reference). The other is steered by the **galvo scanner** onto the opposite face of the sample, and the returning light interferes with the reference at the detector.
3. **Scan.** At every raster position the intensity is recorded with and without the shock, which removes the static interference pattern. The raster is repeated many times from different starting points, so every surface point gets readings at every time *t* after the shock.
4. **Reconstruct.** The readings are reassembled into an intensity map for each time step, played as a video.
5. **Convert to displacement.** For near-normal incidence, a surface displacement *u* changes the phase by

   $$\Delta\phi = \frac{4\pi u}{\lambda}$$

   so the intensity video becomes a displacement video *u(x, y, t)* of the acoustic wave itself.

```mermaid
flowchart LR
    P[Pump laser<br/>pulsed] --> S((Sample))
    L[Probe laser<br/>continuous] --> B[50/50 splitter]
    B -- reference arm --> D[Photodetector]
    B -- sample arm --> G[Galvo scanner]
    G --> S
    S -- reflected probe light --> D
```

## Planned data analysis

The displacement video is first tested with four established methods, to check whether the data are good enough to reveal defects:

- **RMS / energy maps**: collapse the time axis over a window after the direct arrival; defects appear as excess energy or as shadows.
- **Baseline subtraction**: subtract a defect-free reference (or an earlier measurement) to leave only the scattered field.
- **f-k filtering**: mask the direct wave in the 3D Fourier domain to isolate scattered waves without a reference sample.
- **Directivity weighting**: compensate for source directivity and geometric spreading so a uniform sample gives a flat map.

If the data hold usable defect signatures, the next step is a convolutional neural network trained on elastic-wave simulations (plus controlled measurements) to output defect type, position and size.

## Repository layout

```
.
├── README.md
├── SETUP.md                 full build, flash, calibration and troubleshooting guide
├── CLAUDE.md                project notes and handoff state for AI-assisted sessions
├── requirements.txt         Python dependencies (pyserial, numpy)
├── src/
│   ├── galvo.py             laptop control program (serial, patterns, guided calibration)
│   ├── plane_cal.py         calibration maths (plane mm <-> DAC codes), also runs offline
│   ├── raster.py            raster scan planner, state machine and result recorder, also runs offline
│   ├── gui.py               dark dashboard: pointer, calibrated raster scan, live monitoring (Tkinter)
│   └── gui_cal.py           calibration from inside the dashboard (Calibrate... button)
├── firmware/galvo_nano/     Arduino Nano firmware
├── data/
│   ├── calibration/         calibration files written by the `calibrate` action and the dashboard
│   ├── paths/               scan paths as CSV (x_mm, y_mm, laser)
│   └── scans/               raster scan results written by the dashboard
├── docs/                    wiring pinouts, hardware notes, diagrams, kit photos
└── logs/                    run index (per-run logs stay local)
```

## Getting started

Full instructions are in [`SETUP.md`](SETUP.md). The short version, on Linux:

```bash
git clone git@github.com:KeshavRaj0019/Non-Destructive-Optical-Defect-Mapping-System.git
cd Non-Destructive-Optical-Defect-Mapping-System

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Each person creates their own `.venv`; it is not part of the repo.

**No hardware needed** to check your setup:

```bash
python src/plane_cal.py selftest      # simulated scanner and tilted plane
```

**With the scanner connected:**

```bash
python src/galvo.py ports                                  # find the serial port
python src/galvo.py /dev/ttyUSB0 status
python src/galvo.py /dev/ttyUSB0 pattern circle --size 0.2 --pps 5000
python src/galvo.py /dev/ttyUSB0 calibrate --grid 3 --side-mm 100 --laser
python src/galvo.py /dev/ttyUSB0 outline --laser
python src/gui.py /dev/ttyUSB0 --laser                   # dashboard (needs python3-tk); its Calibrate... button replaces the line above
```

Flashing the Nano, wiring the interface board and the serial protocol are covered in [`SETUP.md`](SETUP.md). For wiring pinouts, open hardware questions and photos, start at [`docs/README.md`](docs/README.md).

## Safety

- **The laser stays off in every action unless `--laser` is passed.** A stationary beam (`goto` or `point` with `--laser`) is the most dangerous mode.
- Power up in this order: Nano USB first, then PSU mains. Power down in reverse.
- The power supply is an unbranded mains unit with floating outputs. Do not touch its primary side while plugged in, and meter every new power lead before connecting it (a reversed +/-15 V lead destroys op-amps).
- Start new patterns at `--size 0.2`. Large, fast patterns overheat the galvo coils.
- Do not touch the driver board trimpots; they are factory tuned.

## Working together

Pull before you start, and commit small and often:

```bash
git pull
# ...work...
git add -A
git commit -m "Short description of the change"
git push
```

If you both edit `CLAUDE.md`, merge conflicts are likely. Pull first and keep its "Current status" section current.

## Progress and Video Logs

The videos of the progress on the experimental apparatus setup can be found in the following drive link:

[Progress and video logs (Google Drive)](https://drive.google.com/drive/folders/12iTl76koI7A0RYnXcpf26X6YLkuKwScD)

## Acknowledgements and licence

Project concept: *Non-Destructive Optical Defect Mapping System: Project Ideation Process* (M. Sriraman and D. S. Keshav Raj, IIT Delhi). No licence has been chosen yet, so all rights are reserved by default; add a `LICENSE` file when you decide how others may reuse the work.
