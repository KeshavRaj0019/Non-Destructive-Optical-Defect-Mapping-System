# Raster scan results

Written by `src/gui.py` (one file per scan): `scan_<date>_<time>.csv`.
First line is a comment with the scan settings; then one line per commanded point, saved as the scan runs.

| Column | Meaning |
|---|---|
| index | order in the scan, from 0 |
| row, col | position in the grid: row 0 = top (largest Y), col 0 = smallest X (independent of the scan direction) |
| time_s | seconds since the scan started |
| X_mm, Y_mm | commanded plane position |
| code_x, code_y | DAC codes sent to the Nano |
| laser | 1 if the laser flag was on |

The position is the COMMANDED, calibrated position (open loop), not a measurement.
Its accuracy is the calibration's (see `fit` in the cal file under `data/calibration/`).
