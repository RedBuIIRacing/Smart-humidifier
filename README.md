# Smart Humidifier

A quiet, 3D-printed evaporative humidifier for one room, plus three battery sensor boxes ("hygrostats") that tell it how humid the room is.

![Humidifier and one hygrostat](render/out/01_front_left.png)

> [!WARNING]
> **Not built yet.** This design exists only in CAD. Nobody has printed or assembled it.
> The fit checks pass on the computer model, but several parts were modeled from listings, not measured.
> **Expect fitment issues.** Measure your parts first ([docs/measure-first.md](docs/measure-first.md)) and print a test piece before printing the whole box.
> The v2 firmware isn't written yet either.

## What it does

- Fan pulls room air through a wet wick. Only water vapor comes out: no mist, no white dust, nothing hot.
- One sensor in the humidifier plus three hygrostats in the other corners. It averages all four.
- Set the target humidity with a knob. A 2.42" OLED shows the reading and dims in the dark.
- A pump drips water through a UV-C module onto the wick. Water that isn't absorbed drains back into the tank.
- Emails you when the tank is low.
- Lets the wick dry out when idle, which slows mold.

## Specs

| | |
|---|---|
| Humidifier | 341 × 215 × 333 mm, PETG |
| Hygrostat | 72 × 72 × 33 mm, 1.54" e-paper, 2 × AA |
| Tank | Cambro 2 qt (about 1.9 L) |
| Wick | Honeywell HAC-504 |
| Brain | ESP32 DevKitC (humidifier), XIAO ESP32C3 (hygrostats) |
| Filament | About 2.4 kg PETG |
| Printer | Every part fits a 256 mm bed (Bambu Lab A1). The box prints in pieces |
| Battery life | About 10 months per pair of AAs. Estimate, not measured |

## Status

| Part | State |
|---|---|
| Mechanical design (v2) | Done in CAD. Fit checks pass |
| Real parts measured | No |
| Printed / assembled | No |
| Firmware for v2 | Not started. v1 firmware is in `archive/` |

## Repo layout

```
cad/make_v2.py      Parametric CAD. Change a number, run it, get new STLs
cad/check_fit.py    Overlap, clearance, motion and print-bed checks
cad/fit_report.md   Latest check results
cad/stl/print/      Printed parts, already in print orientation
cad/stl/assembly/   Every part in place, for viewing
render/             Renderer and the 10 renders
docs/               How it works, parts, build, firmware notes
archive/v1/         Old design and firmware. Reference only
```

## Quick start

```sh
pip install -r requirements.txt
cd cad
python3 make_v2.py      # writes the STLs and parts.json
python3 check_fit.py    # writes fit_report.md
```

Renders: see [render/README.md](render/README.md).

## Docs

- [How it works](docs/design.md)
- [Measure these first](docs/measure-first.md)
- [Parts](docs/parts.md)
- [Print and build](docs/build.md)
- [Firmware status and pins](docs/firmware.md)

## Safety

- Low voltage only: a UL-listed 12 V adapter powers everything. Don't wire anything to mains yourself.
- UV-C hurts eyes and skin. The module must stay sealed. Don't run it open.
- UV doesn't replace cleaning. Clean the tank, tray and wick weekly.
- Keep indoor humidity under 50%. Above 60%, mold and dust mites grow.

## Contributing

Built it? Open an issue with what didn't fit and your measurements. That's the most useful thing right now.

## License

[MIT](LICENSE)
