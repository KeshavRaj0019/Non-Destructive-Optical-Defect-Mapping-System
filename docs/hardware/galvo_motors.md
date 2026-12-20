# Galvo motors, mirrors and X/Y mount

Two galvanometer scanners on a black two-axis mount. Together they steer a laser beam in X and Y.
Photos: P04-P11 in [`../photos/`](../photos/README.md). Cable diagram: `board_galvo_cable.svg`
on [`../open_questions.html`](../open_questions.html).

## Identification
| Label | Meaning |
|---|---|
| `X2607 4589` | X galvo of a matched pair |
| `Y2607 4589` | Y galvo of the same pair |
| `3` (blue sticker) | Factory unit or position marker |

The two galvos are a tuned set with this driver. Don't swap them between channels or mix
them with other kits.

## Construction
- **Motor:** moving-magnet galvanometer. Torque is proportional to coil current; rotation
  is limited to small angles.
- **Position sensor:** purple PCB at the back of each motor. An IR LED and photodiodes measure
  the shaft angle for the driver's closed loop.
- **Connector:** white **7-pin** plug on the sensor PCB. Wire colours, in order:
  red, white, black, black, yellow, white, red. Yellow sits off-centre, which shows which way
  round a plug goes. Two grey cables are joined under heat-shrink into each 7-wire lead.
  Which wire is coil, LED, photodiode or supply is **not known** (see the cable diagram for
  how to find out with a meter, only needed if a cable is damaged).
- **Mirrors:** small front-surface mirrors glued to the shaft tips. The X mirror is first in
  the beam path and smaller; the Y mirror is second and larger.
- **Mount:** black anodised aluminium block holding both motors at 90 degrees, mirrors a few
  mm apart, on a steel post in a thumbscrew post holder.

## Beam path
Laser -> X mirror (horizontal) -> Y mirror (vertical) -> target. Align the laser to the centre
of the X mirror. With both axes centred, its reflection must hit the centre of the Y mirror.
In direct mode "centred" is code 0 (`goto 0 0`); with the TL084 it is code 2048 (`H`).

## Mounting and alignment
- Tighten the motor clamp screws only enough to stop rotation; over-tightening distorts the body.
- If a motor is loosened: power on, centre it, rotate the body so the mirror sits mid-angle,
  then re-clamp.
- Bolt the post holder down. A wobbling mount ruins calibration.
- Recalibrate after any change to the mount, the laser position or the target distance.

## Handling and care
- Never touch the mirror faces. Clean with an air blower only; if unavoidable, lens tissue with
  a drop of isopropyl alcohol, one gentle drag.
- Don't push the mirrors by hand or bend the shafts.
- Start every new pattern small (`--size 0.2`). Too much amplitude can drive a mirror into its
  end stop, or the two mirrors into each other.
- Large, fast square waves and sharp-cornered patterns overheat the coils. If a motor is too
  hot to hold, stop and let it cool.
- Plug or unplug the 7-pin connectors only with the driver powered off.
- Keep the cables strain-relieved: a tug pulls on the small sensor PCB.

## Laser safety at the scanner
- The mirrors redirect the full laser power. Stray reflections off the mount and mirror
  edges are hazardous too.
- Beam below eye level, eyewear rated for your wavelength, matte beam stop.
- A stationary beam is more dangerous than a scanned one. If a galvo fails the beam stops
  moving, so never rely on scanning for safety.
