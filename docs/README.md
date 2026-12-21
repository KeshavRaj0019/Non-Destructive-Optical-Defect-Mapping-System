# Galvo scanner docs

Words used here:
- **Driver board:** the purple board that drives the two galvo motors (bought, pre-tuned).
- **Interface board:** the small board you build between the laptop and the driver:
  Arduino Nano + MCP4922 DAC, plus a TL084 level shifter later.
- **Direct mode:** running without the TL084. The DAC drives the driver straight, so the
  mirrors reach one quadrant only. Current setup.

| Doc | What it is for |
|---|---|
| [`../SETUP.md`](../SETUP.md) | How to build, flash, power up and run everything, step by step |
| [`wiring.html`](wiring.html) | **Pins you wire**, with what each pin does: driver J1/J2, PSU O3/O6, MCP4922, TL084, Nano |
| [`open_questions.html`](open_questions.html) | What is still unverified (U1-U19), how to check each, and the full board diagrams |
| [`hardware/driver_board.md`](hardware/driver_board.md) | Driver board: connectors, parts, trimpot rules, safety |
| [`hardware/galvo_motors.md`](hardware/galvo_motors.md) | Galvos, mirrors, mount, beam path, handling |
| [`hardware/power_supply.md`](hardware/power_supply.md) | TF-DP35 supply: which outputs to use, hazards |
| [`photos/README.md`](photos/README.md) | Index of the kit photos P01-P15 |
| [`../data/scans/README.md`](../data/scans/README.md) | Result files written by the GUI raster scan |

Open the `.html` pages in a browser.

## Diagrams
All in [`diagrams/`](diagrams/):
- `interface_direct.svg`, `interface_tl084.svg`: your whole interface board, today and final (top of `wiring.html`).
- `wiring_*.svg`: one per thing you wire (used by `wiring.html`).
- `board_*.svg`: driver board map, driver parts, galvo cable, PSU (used by `open_questions.html`).

They are generated, so edit the scripts, not the SVGs:
```bash
python3 docs/diagrams/src/build_interface.py
python3 docs/diagrams/src/build_wiring.py
python3 docs/diagrams/src/build_board.py
```
Each script checks its own output for overlapping text and labels crossing boxes or lines,
and exits with an error listing any it finds.

Colours in every diagram: green = measured or from a datasheet, orange = seller's label or
assumed (check with a meter), red = unknown.
