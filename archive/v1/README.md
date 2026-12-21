# Quiet Smart Humidifier + 3 Hygrostats

Keeps one room at **35 % humidity** (you can change it from 30 to 50 % on the touch pads).
Three small sensor boxes ("hygrostats") with OLED screens report humidity to the humidifier.
The humidifier averages them, runs a quiet fan when it's too dry, emails
you when it needs water, and runs a UV-C light in the tank.

```
  [Hygrostat 1]   [Hygrostat 2]   [Hygrostat 3]      ESP32-C3 + SHT40 + 1.3" OLED
        \               |               /
         \______ ESP-NOW radio ________/             (no WiFi password needed on these)
                        |
                 [ HUMIDIFIER ]                      ESP32 + 2.42" OLED + fan + UV-C
                        |
                 home WiFi -> Gmail -> your inbox
```

Folder contents

| Path | What it is |
|---|---|
| `firmware/hygrostat_node/` | Code for the 3 sensor boxes |
| `firmware/humidifier_hub/` | Code for the humidifier |
| `enclosure/make_enclosures.py` | Parametric CAD script (rounded design) |
| `enclosure/stl/` | Ready-to-slice STL files |
| `oled_ui_preview.png` | What the screens look like (real fonts) |
| `enclosure_renders.png` | Renders of the printed parts |

---

## 1. Design decisions (read this first)

**Evaporative, not ultrasonic.** Ultrasonic mist makers are silent, but with tap water they
spray minerals into the air as fine white dust, and they also spray out any germs in the
tank. An evaporative design (a fan pulls air through a wet wick) puts out only water vapor,
can't over-humidify much, and nothing gets hot. A large 120 mm fan at low speed and 25 kHz
PWM is close to silent. For skin and lungs, this is the safer choice.

**One humidifier only changes one room.** Put the humidifier and all 3 hygrostats in the
**same room** (for example bed, desk, far wall). If the sensors are in different rooms, the
average won't match the room the humidifier is actually changing.

**A humidifier can't *lower* humidity.** It can only stop adding water. If the room goes
above target, the fan stops. If a single sensor reads above 60 %, the fan stops right away.
Most guidance says to keep indoor humidity at 30 to 50 % and below 60 %, because mold and dust
mites grow above that. So 35 % is a reasonable target.

**Average, with one fix.** The firmware averages all sensors that reported in the last
90 seconds. With all 3 online, it ignores any sensor that is more than 10 % away from the middle
one (for example, one sitting next to the bathroom door), so one bad spot can't trick the
system.

**Dead band (no flicker).** With the target at 35, it starts at 33 % or lower and stops at
36 % or higher. It always stays on or off for at least 2 minutes. When it's further below
target, the fan runs faster. At night (9 pm to 7 am) the fan is capped at 55 % and the screens dim.

**UV-C helps, but it is NOT self-cleaning.** A small UV-C LED slows bacteria and mold in
the *water it can shine on*. It does not remove slime that has already formed on the walls,
mineral scale, or anything in the **wick** (where mold usually grows first). You still need
to clean it: see section 8. The humidifier emails you a reminder every 300 fan-hours.

---

## 2. Parts list

### Hygrostat (×3)

| Part | Qty | Notes |
|---|---|---|
| ESP32-C3 SuperMini | 1 | tiny, USB-C |
| SHT40 breakout (Adafruit 4885 or similar) | 1 | ±1.8 % RH, much better than DHT22 |
| 1.3" OLED 128×64, **SH1106**, I2C (4-pin) | 1 | white or blue |
| USB-C cable + phone charger | 1 | |
| Jumper wire, small screws | — | M2 for the boards, 1 wall screw |

### Humidifier

| Part | Qty | Notes |
|---|---|---|
| ESP32 DevKitC (WROOM-32) | 1 | needs touch pins → classic ESP32 |
| 2.42" OLED 128×64 **SSD1309**, I2C | 1 | many ship in SPI mode, so buy I2C or move the resistors |
| 120 mm 12 V fan, **3-pin**, quiet | 1 | e.g. Noctua NF-P12 redux-1300 |
| Round evaporative wick filter | 1 | **measure it**, then set `WICK_D` / `WICK_H` |
| Food-safe plastic tank ~200×160×100 mm | 1 | set `TANK_*` to yours |
| UV-C LED module, **12 V, 260–280 nm**, waterproof | 1 | see the UV-C warning below |
| MOSFET switch module (D4184 / AOD4184) | 2 | fan + UV, work with 3.3 V logic |
| Non-contact water sensor **XKC-Y25-NPN** | 1 | sticks to the outside of the tank |
| Reed switch, normally-open + 6×3 mm magnet | 2 | lid interlock |
| 12 V 2 A power adapter, **UL-listed** | 1 | + 5.5×2.1 mm panel jack |
| Buck converter 12 V → 5 V (e.g. Mini-360) | 1 | powers the ESP32 + water sensor |
| 1N4007 diode | 1 | across the fan (flyback) |
| 10 kΩ resistor | 1 | water sensor pull-up |
| Copper tape | small | touch pads |
| M3×40 bolts + nuts | 2 | hinge pins |
| M3 / M4 screws | 4 + 2 | fan, UV module |
| Rubber feet, 12 mm | 4 | |

**Fake UV-C warning:** many cheap "UV-C" lights are really UV-A (395 nm, bright purple glow),
which does basically nothing to germs. Real UV-C LEDs list the wavelength (260–280 nm) and the
optical power in mW, and they look like only a faint blue glow.

---

## 3. Wiring

### Hygrostat
```
ESP32-C3        SHT40       OLED (SH1106)
  3V3 --------- VIN ------- VCC
  GND --------- GND ------- GND
  GPIO6 ------- SDA ------- SDA
  GPIO7 ------- SCL ------- SCL
```
Mount the SHT40 in the **bottom vented chamber**, away from the ESP32. The ESP32 warms up a
little, and a sensor sitting next to it reads several % too low.

### Humidifier
```
 12V jack (+) ──┬───────────────► MOSFET #1 V+ ──► FAN (+) ─┐ (1N4007 across fan,
                │                  MOSFET #1 SIG ◄── GPIO25   │  stripe to +)
                │                                 FAN (−) ◄─┘ MOSFET #1 OUT−
                │
                ├── reed switch #1 ──► MOSFET #2 V+ ──► UV-C LED (+)
                │   (HARDWARE lid      MOSFET #2 SIG ◄── GPIO26
                │    interlock)                      UV-C LED (−) ◄─ MOSFET #2 OUT−
                │
                └──► Buck 12V→5V ──► ESP32 5V/VIN, XKC VCC (brown)
 12V jack (−) ── common GND (ESP32 GND, buck GND, MOSFET GNDs, XKC blue)

 ESP32 GPIO21 ── OLED SDA        ESP32 GPIO22 ── OLED SCL      OLED VCC ── 3V3
 ESP32 GPIO27 ── reed switch #2 ── GND      (software sees the lid)
 ESP32 GPIO33 ── XKC OUT (yellow) + 10k to 3V3
 ESP32 GPIO4  ── copper-tape pad "+"        ESP32 GPIO15 ── copper-tape pad "−"
```
Reed switch #1 sits **in the UV LED's power wire**. If the lid is open, the LED physically
can't turn on, even if the code has a bug. Check that your reed switch is rated for the UV
module's current.

---

## 4. Safety

* **Low voltage only.** Everything runs from a UL-listed 12 V adapter. Never wire anything
  to a wall outlet yourself.
* **UV-C hurts eyes and skin.** Never look at it, and never bypass the reed switch. It only
  points down into the water. If you can see a glow through the vents, add a longer shroud.
* **UV-C breaks down plastic over time** (PLA, PETG, and the polypropylene tank). Line the area
  around the LED with aluminum tape, and check the tank every few months for cracks or brittleness.
* **Keep water away from electronics.** The ESP32 lives in the sealed front bay of the lid.
  Seal the cable hole with hot glue.
* New to soldering? Have someone experienced check your work before the first power-on.

---

## 5. Printing

* **Material: PETG** (handles moisture and heat better than PLA). 3 walls, 20 % infill.
* `hub_body`: print open side up. It's 215 mm wide and 214 mm tall, so it needs a 220+ mm bed
  (fits Bambu P1/X1/A1, Prusa MK4 is too short → make `WICK_H` smaller).
* `hub_cap`: print upside down (top surface on the bed) with tree supports for the collar.
* `node_front`: face down, no supports. `node_back`: flat.
* Change any size in the PARAMETERS block of `make_enclosures.py`, then run
  `pip install manifold3d trimesh` and `python make_enclosures.py` to regenerate the STLs.

---

## 6. Software setup

1. Install **Arduino IDE 2**. In Settings → Additional boards URLs, add
   `https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json`,
   then Boards Manager → install **esp32 by Espressif**. (This code was compiled against core 4.0.0.)
2. Library Manager → install **U8g2** and **Adafruit SHT4x** (say yes to its dependencies).
3. **Hygrostats:** open `hygrostat_node.ino` and set `NODE_ID` (1, 2, 3), `NODE_NAME`, and
   `WIFI_SSID` (only the name, no password). Board: *ESP32C3 Dev Module*, *USB CDC On Boot:
   Enabled*. Upload to each one with a different `NODE_ID`.
4. **Email:** make a **separate Gmail account** just for the humidifier (its password is stored on
   the chip). Turn on 2-Step Verification for that account → Google Account → Security →
   **App passwords** → create one. Some managed or school
   accounts do not allow app passwords.
5. **Humidifier:** open `humidifier_hub.ino` and fill in `WIFI_SSID`, `WIFI_PASS`,
   `SMTP_USER`, `SMTP_APP_PASSWORD`. Board: *ESP32 Dev Module*. Upload.
6. Open the Serial Monitor (115200). You should see `WiFi connected`, and the hygrostats' dots
   on the humidifier screen should fill in within about 30 s.

**Security note:** the email code skips checking Google's certificate (`setInsecure`). That
keeps it simple, but someone who could intercept your home WiFi traffic could steal the
**bot** account's app password. That's why you use a throwaway account, not your real one.

---

## 7. First run and calibration

1. **Check the water sensor:** with water in the tank, the screen should show a filled
   drop. If it's backwards, change `WATER_PRESENT_LEVEL` to `HIGH`. Put the sensor at about 25 %
   tank height so you get the email before it's totally empty.
2. **Salt test (makes your 3 sensors agree):** put a bottle cap of table salt with a few drops
   of water (damp, not dissolved) in a sealed zip bag or box with all 3 hygrostats. Wait
   8 hours. The air inside settles at **75 % RH**. Set each node's `RH_OFFSET` to
   `75 − reading` and re-upload.
3. **Touch pads:** tap once to show the target, then tap `+` / `−` to change it. It saves
   itself after 3 seconds.

---

## 8. Maintenance (UV doesn't replace this)

| When | Do |
|---|---|
| Every refill | Use distilled or filtered water (less scale on the wick) |
| Weekly | Empty the tank, wipe it, rinse the wick |
| Email reminder (300 fan-hours) | Soak tank + wick in white vinegar 20 min, rinse well |
| Every 1–2 months | Replace the wick if it's stiff, crusty, or smells |

---

## 9. Tuning knobs (top of `humidifier_hub.ino`)

`DEFAULT_TARGET`, `START_BELOW`, `STOP_ABOVE`, `SAFETY_MAX_RH`, `FAN_MIN_PCT`,
`FAN_NIGHT_MAX_PCT`, `NIGHT_START_HOUR`, `UV_RUN_MIN`, `UV_EVERY_HOURS`, `WICK_REMIND_HOURS`.

If the fan clicks or doesn't start at low speed, raise `FAN_MIN_PCT` to 50. If the room never
reaches the target, the wick is the bottleneck: use a taller or wider wick, or a lower tank (only
the part of the wick *above* the tank rim gets airflow).
