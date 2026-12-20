# Run logs

Written automatically by `src/galvo.py` on every run except `ports`. Nothing else writes here.

| Path | What | In git? |
|---|---|---|
| `run_index.csv` | One row per run: start time, duration, action, arguments, port, DAC mode, status (ok / error / interrupted), error and warning counts, first problem, log file | yes |
| `runs/YYYY-MM-DD/HHMMSS_<action>.log` | Full log of one run: command line, settings, every serial command (`>`) and reply (`<`), info, `WARN`, `ERROR`, and an end line with the totals | no (local only, see `.gitignore`) |

What counts as a problem:
- **ERROR:** the Nano replied `err...` or nothing within 2 s, the port did not open, no `ready` from the Nano, a calibration file from the other DAC mode, or any other crash. The run's status is `error`.
- **WARN:** coordinates outside 0..4095 that were clipped, a calibration fit error above 1% of the square's side, a point outside the calibrated square, or Ctrl-C. Warnings don't change the status, except Ctrl-C (`interrupted`).

Quick look at recent trouble:
```bash
column -s, -t < logs/run_index.csv | tail -20          # last 20 runs
grep -h "ERROR\|WARN" logs/runs/*/*.log | sort | uniq -c | sort -rn | head   # most frequent problems
```
