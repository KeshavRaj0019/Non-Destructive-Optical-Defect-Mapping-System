# Power supply - Taifeng TF-DP35 (PCB V3.0)

Open-frame switch-mode supply. Gives the +/-15 V rails for the galvo driver (and, later, for
the TL084 on the interface board). Photos: P12-P15 in [`../photos/`](../photos/README.md).
Diagrams: `wiring_psu_outputs.svg` on [`../wiring.html`](../wiring.html) and `board_psu.svg`
on [`../open_questions.html`](../open_questions.html).

## Ratings (label, photo P15)
| Parameter | Value |
|---|---|
| Input | AC 100-240 V, 47-60 Hz (230 V mains is fine) |
| V1 | +15 V DC, 2.2 A |
| V2 | -15 V DC, 0.8 A |

## Connectors (view of photo P12: DC outputs at the top, mains at the bottom, bracket on the left)
| Connector | Pins | Job |
|---|---|---|
| AC input, white, marked `AC100-240V` | 2 | Live / Neutral. No earth pin |
| O3, O6: the column of output housings next to LED1 | 3 fitted | -15 V / 0 V / +15 V, left to right (assumed from silkscreen) |
| O1, O2, O4, O5: the other four housings | only 2 of 3 fitted | Unknown rail: **don't use** until measured |
| LED1, green | - | On = outputs live |

There is no earth terminal on the PCB. Bond the aluminium bracket to mains earth with a ring
terminal under one of its screws.

**Check before first use:** PSU alone, nothing connected. Black probe on the middle pin of O3,
red on each outer pin: expect -15 V and +15 V. Repeat on O6.

## Connections in this project
| Output | Goes to |
|---|---|
| O3 | Driver J1 (red). By the labels, O3 runs -,0,+ while J1 runs +,0,-: wire by function and meter each lead end to end |
| O6 | Interface board TL084 (+/-15 V, 0 V). Not needed until the TL084 is fitted |
| 0 V | Common ground point with the Nano GND and the driver ground |

## Components
| Ref / part | Job |
|---|---|
| F1 T2.5A 250V | Slow-blow input fuse |
| LF1, CX1 (yellow), CY1/CY2 (blue) | EMI filter |
| BD1 | Bridge rectifier (230 VAC -> ~325 VDC) |
| C1 (large brown cap) | High-voltage bulk storage |
| TO-220 on finned heatsink | Switching IC |
| T1 (yellow transformer) | Flyback transformer: isolation and +/-15 V windings |
| PC1 | Optocoupler carrying feedback across the isolation barrier |
| D3/D4/D5, output caps, inductor | Output rectification and filtering |

## Hazard zones
- **Primary (dangerous):** the AC connector side, fuse, choke, BD1, C1, the heatsinked switcher
  and the primary of T1. 230 VAC and ~325 VDC.
- **Secondary:** the output side after T1 and PC1. +/-15 V only.

## Safety
- Never touch the board while it is plugged in.
- **C1 can hold a lethal charge for minutes after unplugging.** Wait, then measure across C1
  before touching.
- Mount it in a closed, ventilated enclosure with a fused, switched IEC inlet. Keep AC wiring
  strain-relieved and away from signal cables. Keep the bracket earthed.
- Stay within 2.2 A on +15 V and 0.8 A on -15 V in total.
- Check the polarity of every lead before plugging in: reversed +/-15 V destroys the driver
  and the TL084.
- Power order: Nano USB first, then the PSU. Switch the PSU off first.
- If the fuse blows, find the cause, then replace it with the same rating (T2.5A 250V).
