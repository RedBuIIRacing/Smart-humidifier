# How it works

## Why evaporative

Ultrasonic humidifiers are silent but spray tap-water minerals as white dust, and they spray out any germs in the tank. Evaporative ones only put out water vapor, can't easily overshoot, and nothing gets hot. A big fan at low speed is close to silent.

## Layout

![Cutaway](../render/out/05_cutaway_front.png)

**Left column**
- Top: 120 mm fan behind the front grille. This is where air leaves.
- Bottom: 2.42" OLED, knob, light sensor, ESP32, MOSFET boards, UV-C module.

**Right column**
- Bottom: 2 qt tank behind a lift-off door (2 pegs at the bottom, 2 magnets at the top). A reed switch tells the board when the door is off.
- Middle: drip tray (a Cambro SFC2 lid, upside down) with the wick standing in it.
- Top: deck plate, wick collar, lift-off lid. Moist air crosses to the fan through a plenum.

The humidifier's own SHT40 sits low on the back behind a vent cover, sealed off from the damp tank bay.

## Water loop

Pump in the tank → UV-C module → drip ring on top of the wick → wick → tray → drain tube → tank.

- The drain tube's end stays under water, so there's no dripping sound.
- No printed part holds standing water. The tank and tray are molded food-grade plastic.
- No pumping while idle, so the wick dries out between runs.
- A non-contact sensor (XKC-Y25) on the tank wall triggers the low-water email.

## Hygrostats

Three boxes, one in each of the other corners of the room. E-paper screen, SHT40 sensor, XIAO ESP32C3, 2 × AA through a TPS63900 converter. One reading every 2 minutes, then deep sleep.

E-paper keeps the image with no power, so the screen costs almost nothing between updates.

## Design choices you might question

- **Wick above the tank, not beside it.** Beside it made the box about 410 mm wide and needed a second drain.
- **No hourly UV circulation while idle.** It would keep the wick wet and defeat the dry-out.
- **Small tank.** Standing water grows germs. Change it daily.
- **Air path:** fan 93 cm², intake slots 121 cm², plenum 56 cm², exit grille 45 cm². The grille is the bottleneck. Fine at night speeds, caps top speed a bit.

## Limits

- One humidifier only changes one room. Keep all hygrostats in that room.
- It can't lower humidity. It can only stop.
- UV-C only treats water it shines on. It does nothing for slime on walls or mold in the wick.
