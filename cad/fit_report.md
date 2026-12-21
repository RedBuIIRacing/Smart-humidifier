# Fit report - Smart Humidifier v2

Box: 341.2 x 215.0 x 333.0 mm (W x D x H). Hygrostat: 72 x 72 x 33 mm.

## 1. Parts overlapping each other (1225 pairs checked, limit 0.5 mm3)
- none

## 1b. Parts not touching anything (would be floating)
- none

## 2. Clearances (mm)
- tank / R_lower: 1.97 (need 1.0) rests on it; side gap >= 1.97
- tank / door: 5.4 (need 1.0) ok
- tank / tray_bar_front: 20.0 (need 1.0) ok
- tank / pump_bundle: 20.0 (need 0.0) ok
- wick / R_upper: 8.0 (need 3.0) ok
- wick / collar: 1.5 (need 0.3) ok
- wick / tray_lid: 2.0 (need 0.0) rests on it; side gap >= 2.00
- tray_lid / R_lower: 3.2 (need 0.3) ok
- tray_lid / R_upper: 1.37 (need 0.3) rests on it; side gap >= 1.37
- collar / deck: 0.5 (need 0.3) rests on it; side gap >= 0.50
- collar / R_lid: 2.0 (need 1.0) ok
- fan / L_upper: 1.9 (need 0.3) rests on it; side gap >= 1.90
- uv_module / L_lower: 2.0 (need 0.3) rests on it; side gap >= 2.00
- esp32 / L_lower: 0.3 (need 0.0) rests on it; side gap >= 0.30
- oled / L_lower: 0.3 (need 0.0) rests on it; side gap >= 0.30
- pump / tank: 2.0 (need 1.0) rests on it; side gap >= 2.00
- feed_tube / R_upper: 5.22 (need 1.0) ok
- feed_tube / R_lower: 0.99 (need 1.0) ok
- feed_tube / wick: 20.0 (need 0.5) ok
- feed_tube / tank: 17.76 (need 1.0) ok
- drain_tube / pump: 1.5 (need 0.5) ok
- pump_bundle / L_lower: 5.0 (need 0.5) ok
- pump_bundle / R_lower: 5.0 (need 0.5) ok
- h_cells / hyg_back: 0.94 (need 0.3) ok
- h_epd / hyg_front: 0.3 (need 0.0) rests on it; side gap >= 0.30
- h_holder / hyg_front: 0.75 (need 0.0) ok
- h_xiao / h_epd: 0.4 (need 0.2) ok
- h_cap / h_holder: 0.6 (need 0.2) ok
- h_tps / h_epd: 0.4 (need 0.2) ok

## 3. Moving parts
- tank slides out the front (door removed): clear
- pump lifted 97 mm then out the door (pump top reaches z=143.8, bars start at z=149.0): clear
- wick lifted out through the deck hole: clear
- drip tray lifted out the top: clear
- R_lid lifts off: clear
- deck plate lifts off: clear
- door tilts out 0-25 deg on its pegs: clear
- fan slides up into the fan chamber: clear
- space for a UV module up to 40 x 40 x 175 mm: clear
- AA cells lift out through the battery door: clear
- e-paper board drops into its fence: clear

## 4. Printing on the Bambu Lab A1 (256 x 256 x 256 mm)
- L_lower x1: 142.0 x 215.0 x 150.8 mm, fits, overhang 27.9 cm2, printed upright
- L_shelf x1: 136.0 x 209.0 x 2.4 mm, fits, overhang 0.0 cm2, printed upright
- L_upper x1: 142.0 x 215.0 x 185.6 mm, fits, overhang 23.0 cm2, printed roof_down
- R_lower x1: 199.2 x 215.0 x 150.8 mm, fits, overhang 33.8 cm2, printed upright
- door x1: 194.2 x 146.4 x 16.0 mm, fits, overhang 15.1 cm2, printed front_down
- uv_saddle_a x1: 28.0 x 8.0 x 10.1 mm, fits, overhang 1.1 cm2, printed upright
- uv_saddle_b x1: 28.0 x 8.0 x 10.1 mm, fits, overhang 1.1 cm2, printed upright
- sht_cover x1: 34.0 x 28.0 x 2.0 mm, fits, overhang 0.0 cm2, printed back_down
- tray_bar_front x1: 196.6 x 4.0 x 5.0 mm, fits, overhang 0.0 cm2, printed upright
- tray_bar_back x1: 196.6 x 4.0 x 5.0 mm, fits, overhang 0.0 cm2, printed upright
- R_upper x1: 199.2 x 215.0 x 154.0 mm, fits, overhang 6.9 cm2, printed upright
- deck x1: 199.2 x 215.0 x 2.4 mm, fits, overhang 0.0 cm2, printed upright
- collar x1: 190.0 x 190.0 x 25.4 mm, fits, overhang 0.0 cm2, printed roof_down
- R_lid x1: 199.2 x 215.0 x 36.6 mm, fits, overhang 25.6 cm2, printed roof_down
- knob x1: 25.9 x 25.9 x 14.0 mm, fits, overhang 0.0 cm2, printed front_down
- xkc_cup x1: 32.0 x 32.0 x 18.2 mm, fits, overhang 1.0 cm2, printed front_down
- oled_clamp x1: 10.0 x 54.7 x 2.4 mm, fits, overhang 0.0 cm2, printed front_down
- hyg_front x3: 72.0 x 72.0 x 30.6 mm, fits, overhang 8.9 cm2, printed face_frame
- hyg_back x3: 72.0 x 72.0 x 2.4 mm, fits, overhang 0.6 cm2, printed face_frame
- hyg_door x3: 60.0 x 31.5 x 2.4 mm, fits, overhang 0.3 cm2, printed face_frame
- hyg_clips x3: 63.0 x 31.0 x 4.0 mm, fits, overhang 0.0 cm2, printed face_frame

## 5. Dimension checks
- OLED window margin around the active area (each side): 1.50 x 1.76 mm (>= 1 mm) ok
- e-paper window margin if active area is 27.0 mm: 1.30 mm (>= 0.5 mm) ok
- e-paper window margin if active area is 27.6 mm: 1.00 mm (>= 0.5 mm) ok
- knob shaft sticking out of the front: 10.9 mm (knob bore takes 9.5) (>= 8 mm) ok
- water sensor reaches the tank if its bottom is 160 mm: tank wall at y=181.8, cup travel 177.2-189.2 (inside travel) ok
- water sensor reaches the tank if its bottom is 165 mm: tank wall at y=183.9, cup travel 177.2-189.2 (inside travel) ok
- water sensor reaches the tank if its bottom is 170 mm: tank wall at y=185.9, cup travel 177.2-189.2 (inside travel) ok
- water sensor reaches the tank if its bottom is 175 mm: tank wall at y=187.9, cup travel 177.2-189.2 (inside travel) ok
- wick 145 mm fits inside the tray: 21.2 mm each side (>= 2 mm) ok
- wick 145 mm passes the deck hole: 20.5 mm each side (>= 1 mm) ok
- wick 165 mm fits inside the tray: 11.2 mm each side (>= 2 mm) ok
- wick 165 mm passes the deck hole: 10.5 mm each side (>= 1 mm) ok
- wick 178 mm fits inside the tray: 4.8 mm each side (>= 2 mm) ok
- wick 178 mm passes the deck hole: 4.0 mm each side (>= 1 mm) ok
- collar skirt overlaps a 121 mm tall wick: 4.0 mm (>= 3 mm (seal)) ok
- collar skirt overlaps a 127 mm tall wick: 10.0 mm (>= 3 mm (seal)) ok
- drain tube end under water when the tank is nearly empty: end at z=5.9, refill alarm at water z~21 (end below alarm level) ok
- tray floor above tank rim (gravity drain): 55.2 mm (> 20 mm) ok
- tank opening clears the door opening width: tank 184.15 vs opening 194.2 (opening wider) ok
- tank height vs door opening height: 98.4 vs 144.6 (opening taller) ok
- water above the pump inlet when alarm fires: alarm at ~17 mm water depth (>= 15 mm) ok
- water left when the refill email goes out (estimate): 430 mL of 1,900 (info) ok

## 6. Air path open areas (cm2)
- fan swept area: 93
- exit grille open area: 45
- plenum opening: 56
- intake slots (side + back): 121
- wick inner surface: 431
