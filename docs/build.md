# Print and build

**Untested.** Nobody has built this yet. These steps are the plan, not a proven process. Read [measure-first.md](measure-first.md) before printing.

## Print

- PETG, 0.2 mm layers, 4 walls (the 2.6 mm walls then print solid).
- STLs in `cad/stl/print/` are already in print orientation.
- Every part fits a 256 × 256 × 256 mm bed. Tallest is `L_upper` at 186 mm.
- Use a brim if corners lift on the big rounded pieces.
- There's a 58 mm bridge over the OLED window. Run the part fan at 100%.
- Hygrostat parts (`hyg_*`) print 3 times each.

Print list and sizes: `cad/fit_report.md`, section 4.

## Assemble

No step-by-step guide yet. It gets written after the first real build. Use the renders in `render/out/` (cutaways, exploded view) and `cad/stl/assembly/` to see where each part goes.

- Seal the sensor cable notch in the back pocket with hot glue.
- Put foam gasket tape on the lid-to-fan-chamber joint, the deck and the collar top.

## Daily use

1. Lift off the door.
2. Lift the pump out of the tank (48 mm of room above it).
3. Slide the tank out. Empty it, refill with distilled water.
4. Put it all back.

## Weekly cleaning

1. Lift off the lid, then the collar and drip ring (unplugs at a push-fit joint).
2. Lift out the wick, then the tray.
3. Rinse tank, tray, pump and tubes with white vinegar. Rinse with water after.
4. Replace the wick when it's stiff, crusty or smells.
