# Galvo driver board (purple, dual-channel X/Y)

Analog closed-loop servo amplifier for both galvo motors. It takes one voltage per axis
(-5..+5 V, 0 V = centre) and holds each mirror at the matching angle, using the position
sensor inside each galvo.

Pinouts and diagrams: [`../wiring.html`](../wiring.html) (the plugs you connect) and
[`../open_questions.html`](../open_questions.html) (full board map, every part, open questions).
Photos: P01-P03 in [`../photos/`](../photos/README.md).

## Physical description
- Purple PCB screwed to an L-shaped aluminium bracket. The bracket is the heatsink for the
  output stage: never separate them.
- Front edge: 8 blue multiturn trimpots "W103" (10 kohm). From the left: 1, a group of 3,
  the signal input J2, a group of 3, then 1.
- Back edge (on the bracket): 2 TO-220 power devices on blue insulating pads, with 2 bulk
  electrolytic capacitors between them.

## Connectors (trimpots toward you)

| Ref | Where | Pins | Job | Use |
|---|---|---|---|---|
| J1 | Back-centre, **red** | 3 | Power in: +15 V / 0 V / -15 V (left to right) | From PSU output O3 |
| J4 | Just in front of J1, white, horizontal | 3 | Mirror position **out**: PY / G / PX | Leave unconnected |
| J2 | Front-centre between the trimpots, white, vertical | 3 | XY signal in: Y (back) / G / X (front) | From your interface board |
| JX | Left edge, white ("X" on silkscreen) | 7 | X galvo cable | Pre-wired: don't re-pin |
| JY | Right edge, white ("Y" on silkscreen) | 7 | Y galvo cable | Pre-wired: don't re-pin |

What is confirmed: J1 middle and J4 middle (G) are the same node (meter, 17 Dec), so J1 middle
is 0 V. J1's outer pins and J2's order come from the seller's labels only: check them as in
`open_questions.html` (U3, U4) before power.

## Input signal in this project
- J2 X and Y: single-ended, about 100 kohm (seller). 0 V = mirror centred, -5..+5 V = full range.
- J2 G: signal ground, to the interface board's GND.
- Now (no TL084): the MCP4922 drives X and Y directly with 0..5 V, so only one quadrant is
  reachable (`SETUP.md`, "direct mode").
- Later (with TL084): -5..+5 V from the TL084 level shifter.

## Parts on the board

| Part | Qty | Likely identity | Job |
|---|---|---|---|
| SOIC-14 ICs (ST logo) | 4 | Quad op-amps, marking unread | Sensor amplifier, error amplifier, damping |
| SOP-8 IC beside J2 | 1 | AiP358 dual op-amp (seller) | Probably the input buffer |
| TO-220 on bracket | 2 | Power op-amp (TDA2030/LM1875 class?), marking unread | Coil current, one per axis |
| TO-92 next to each galvo plug | 2 | Unknown | Probably feeds the sensor LED |
| "R100" resistors | 2 | 0.1 ohm | Coil-current sense |
| Electrolytics | 2 | Bulk caps, value unread | +/-15 V storage for fast moves |
| W103 trimpots | 8 | 10 kohm, 3296-type | Servo tuning (which does what: unknown) |

## Trimpot rules
- Factory-tuned for these galvos. Photograph them and mark each slot before touching anything.
- Adjust only with a test pattern running, a plastic tool and small turns.
- A squeal, buzz or hot galvo means oscillation. Power off immediately.

## Safety
- Reversed +/-15 V destroys the op-amps instantly. Check every new lead with a meter.
- Never plug or unplug the galvo connectors while powered.
- Never power the board with a galvo disconnected or the coil outputs shorted.
- The TO-220 tabs may sit at supply voltage. Keep tools and wires off them.
- Power order: Nano USB first, then mains. Power down in reverse. With the TL084 fitted, a
  DAC at 0 V commands -5 V and slams the mirrors to one end. (In direct mode 0 V is centre,
  so this risk goes away until the TL084 is fitted.)
- Use ESD precautions when handling the board.

## Quick test
1. Driver alone: PSU O3 to J1, jumper J2 X and Y to G. Power on, no laser: the mirrors
   should be still and silent.
2. With the interface board: `python src/galvo.py /dev/ttyUSB0 pattern circle --size 0.2 --pps 5000`.
   After 1 minute the galvos should be warm, not hot.
