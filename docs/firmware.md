# Firmware

**v2 firmware doesn't exist yet.**

`archive/v1/firmware/` has working code for the v1 hardware: averaging, dead band, night mode, ESP-NOW link between hygrostats and humidifier, Gmail alerts. It's a starting point. It won't run v2 as-is because v1 used:

- Touch pads instead of the knob
- OLED hygrostats on USB power instead of e-paper on AAs (no deep sleep)
- No pump, no light sensor, no door reed switch

## Planned pins (ESP32 DevKitC)

| Function | GPIO |
|---|---|
| I2C SDA / SCL | 21 / 22 |
| Encoder A / B / push | 32 / 35 / 34 (pull-ups on the board) |
| Fan PWM | 25 |
| Pump PWM | 26 |
| UV on/off | 27 |
| Water sensor | 33 |
| Door reed | 13 |

I2C addresses: OLED 0x3C, VEML7700 0x10, SHT40 0x44. No clashes.

## Behavior to keep from v1

- Average sensors heard in the last 90 s. With all 3 online, drop any more than 10 points from the median.
- Dead band: start at target − 2, stop at target + 1. Stay on or off at least 2 minutes.
- Stop at once if any sensor reads above 60%.
- Night (9 pm to 7 am): cap fan at 55%, dim the screen.

## New for v2

- Knob sets the target (30–50%). Light sensor dims the OLED.
- Pump runs only while the fan runs. UV runs only while the pump runs and the door is closed.
- No pumping while idle, so the wick dries out.
- Hygrostats: read every 2 minutes, update e-paper, deep sleep.

## Email alerts

Use a separate throwaway Gmail account with an app password. The v1 code skips TLS certificate checks, so don't use your real account.
