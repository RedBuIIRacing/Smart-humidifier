# Measure these first

These parts were modeled from listings or guesses. **They're the most likely fitment problems.** Measure yours, change the number at the top of `cad/make_v2.py`, re-run `make_v2.py` and `check_fit.py`, then print.

| Part | Variable | Notes |
|---|---|---|
| HAC-504 wick | `WICK_OD`, `WICK_H` | Listings say 145–178 mm across. Design handles 145–178 mm wide, 121–127 mm tall. Only `collar.stl` changes |
| Cambro 2 qt tank, bottom | `TANK_BOT` | Water sensor spring cup covers 160–175 mm. Outside that, move `XKC_SLEEVE_Y` |
| 2.42" OLED active area | `OLED_AA`, `OLED_WIN` | Assumed centered on the board. 1.5 mm margin each side |
| 1.54" e-paper glass and connector | `EPD_GLASS`, clip positions | Connector assumed on the back, right end |
| TPS63900 board | `TPS` | No ready-made board verified. 20 × 15 × 4 mm reserved |
| UV-C module | `UV_BODY` | Modeled 23 × 23 × 136 mm. Anything up to 40 × 40 × 175 mm fits; reprint the saddles |
| Pump outlet | `pump()` | Modeled on the side. If it points up, tilt the pump to lift it out |

## Before printing the whole box

Print the parts that touch bought parts first: `collar`, `oled_clamp`, `knob`, `xkc_cup`, one `hyg_front`. Check them against the real parts. The big shell pieces take days and about 2.2 kg of filament.
