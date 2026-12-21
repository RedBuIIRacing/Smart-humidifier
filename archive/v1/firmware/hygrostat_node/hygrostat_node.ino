/*
  HYGROSTAT NODE  (make 3 of these — set NODE_ID to 1, 2, 3)
  ---------------------------------------------------------
  Board : ESP32-C3 SuperMini  (Arduino IDE board: "ESP32C3 Dev Module",
          Tools > USB CDC On Boot: Enabled)
  Parts : SHT40 humidity sensor (I2C) + 1.3" SH1106 128x64 OLED (I2C)
  Libs  : U8g2 (olikraus), Adafruit SHT4x (installs BusIO + Unified Sensor)

  Wiring (both I2C parts share the same 4 wires):
    3V3 -> VCC (OLED + SHT40)     GND -> GND
    GPIO6 -> SDA                  GPIO7 -> SCL

  What it does:
    - reads humidity every 5 s, shows it big on the OLED
    - sends it to the humidifier over ESP-NOW (no router login needed)
    - shows the humidifier's average + target, and dims at night
*/
#include <WiFi.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <Wire.h>
#include <U8g2lib.h>
#include <Adafruit_SHT4x.h>
#include "protocol.h"

// ======================= CONFIG =======================
#define NODE_ID        1                 // 1, 2 or 3 — DIFFERENT on each unit
#define NODE_NAME      "BED"             // short label shown on screen (max ~8 chars)
#define WIFI_SSID      "YourHomeWiFi"    // your router's name — used ONLY to find its channel
#define RH_OFFSET      0.0f              // calibration: add/subtract after the salt test
#define SDA_PIN        6
#define SCL_PIN        7
#define READ_EVERY_MS  5000
#define SEND_EVERY_MS  10000
// ======================================================

U8G2_SH1106_128X64_NONAME_F_HW_I2C oled(U8G2_R0, U8X8_PIN_NONE);
Adafruit_SHT4x sht;

static const uint8_t BCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static StatusMsg lastStatus;
static volatile uint32_t lastStatusMs = 0;
static volatile bool haveStatus = false;

float rh = NAN, tempC = NAN;
uint16_t seq = 0;
uint8_t channel = 0;
uint32_t lastRead = 0, lastSend = 0, lastShift = 0, lastRescan = 0;
int8_t shiftX = 0, shiftY = 0;   // tiny pixel shift to prevent OLED burn-in

// ---------- ESP-NOW ----------
void onRecv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  if (len != (int)sizeof(StatusMsg)) return;
  StatusMsg m;
  memcpy(&m, data, sizeof(m));
  if (m.magic != HUMI_MAGIC || m.type != MSG_STATUS) return;
  portENTER_CRITICAL_ISR(&mux);
  lastStatus = m;
  lastStatusMs = millis();
  haveStatus = true;
  portEXIT_CRITICAL_ISR(&mux);
}

void setChannel(uint8_t ch) {
  esp_wifi_set_promiscuous(true);
  esp_wifi_set_channel(ch, WIFI_SECOND_CHAN_NONE);
  esp_wifi_set_promiscuous(false);
  channel = ch;
}

// The humidifier is connected to the router, so it talks on the router's channel.
// We find that channel by scanning for the router's name (no password needed).
uint8_t findRouterChannel() {
  int n = WiFi.scanNetworks();
  uint8_t ch = 0;
  for (int i = 0; i < n; i++) {
    if (WiFi.SSID(i) == WIFI_SSID) { ch = WiFi.channel(i); break; }
  }
  WiFi.scanDelete();
  return ch;
}

void connectRadio() {
  uint8_t ch = findRouterChannel();
  if (ch == 0) ch = (channel % 13) + 1;   // router not found: try the next channel
  setChannel(ch);
  Serial.printf("ESP-NOW on channel %u\n", ch);
}

// ---------- display ----------
void drawDot(int x, int y, bool filled) {
  if (filled) oled.drawDisc(x, y, 2); else oled.drawCircle(x, y, 2);
}

void drawScreen() {
  StatusMsg s;
  bool linked;
  portENTER_CRITICAL(&mux);
  s = lastStatus;
  linked = haveStatus && (millis() - lastStatusMs < 30000);
  portEXIT_CRITICAL(&mux);

  oled.setContrast(linked && s.night ? 1 : 60);   // low contrast = longer OLED life
  oled.clearBuffer();
  const int ox = shiftX, oy = shiftY;

  // top row: name (left), link dot (right)
  oled.setFont(u8g2_font_helvR08_tr);
  oled.drawStr(2 + ox, 9 + oy, NODE_NAME);
  drawDot(123 + ox, 5 + oy, linked);

  // big humidity number
  char buf[16];
  if (isnan(rh)) strcpy(buf, "--"); else snprintf(buf, sizeof(buf), "%d", (int)lroundf(rh));
  oled.setFont(u8g2_font_logisoso38_tn);
  int w = oled.getStrWidth(buf);
  int x = (128 - w - 14) / 2;
  oled.drawStr(x + ox, 52 + oy, buf);
  oled.setFont(u8g2_font_helvB10_tr);
  oled.drawStr(x + w + 3 + ox, 26 + oy, "%");

  // bottom row: temperature (left), avg / target (right)
  oled.setFont(u8g2_font_helvR08_tr);
  if (!isnan(tempC)) {
    snprintf(buf, sizeof(buf), "%.0f\xb0" "F", tempC * 9.0f / 5.0f + 32.0f);
    oled.setFont(u8g2_font_helvR08_tf);   // _tf has the degree sign
    oled.drawStr(2 + ox, 63 + oy, buf);
    oled.setFont(u8g2_font_helvR08_tr);
  }
  if (linked) {
    if (s.state == ST_REFILL)      strcpy(buf, "REFILL");
    else if (isnan(s.avg))         snprintf(buf, sizeof(buf), "set %u", s.target);
    else                           snprintf(buf, sizeof(buf), "avg %d / %u", (int)lroundf(s.avg), s.target);
  } else {
    strcpy(buf, "searching");
  }
  oled.drawStr(126 - oled.getStrWidth(buf) + ox, 63 + oy, buf);
  oled.sendBuffer();
}

// ---------- setup / loop ----------
void setup() {
  Serial.begin(115200);
  Wire.begin(SDA_PIN, SCL_PIN);
  oled.begin();
  oled.setContrast(60);

  if (!sht.begin(&Wire)) Serial.println("SHT40 not found — check wiring");
  sht.setPrecision(SHT4X_HIGH_PRECISION);
  sht.setHeater(SHT4X_NO_HEATER);

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  connectRadio();

  if (esp_now_init() != ESP_OK) { Serial.println("ESP-NOW init failed"); ESP.restart(); }
  esp_now_register_recv_cb(onRecv);
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, BCAST, 6);
  peer.channel = 0;          // 0 = "whatever channel the radio is on now"
  peer.encrypt = false;
  esp_now_add_peer(&peer);
  lastRescan = millis();
}

void loop() {
  uint32_t now = millis();

  if (now - lastRead >= READ_EVERY_MS || lastRead == 0) {
    lastRead = now;
    sensors_event_t h, t;
    if (sht.getEvent(&h, &t)) {
      rh = constrain(h.relative_humidity + RH_OFFSET, 0.0f, 100.0f);
      tempC = t.temperature;
    } else {
      rh = NAN;
    }
  }

  if (now - lastSend >= SEND_EVERY_MS && !isnan(rh)) {
    lastSend = now;
    ReadingMsg m = {HUMI_MAGIC, MSG_READING, NODE_ID, seq++, rh, tempC};
    esp_now_send(BCAST, (const uint8_t *)&m, sizeof(m));
  }

  // lost the humidifier for 60 s? (router may have changed channel) -> rescan
  bool lost = !haveStatus || (now - lastStatusMs > 60000);
  if (lost && now - lastRescan > 60000) {
    lastRescan = now;
    connectRadio();
  }

  if (now - lastShift > 60000) {       // move everything by 1 px each minute
    lastShift = now;
    shiftX = (int8_t)random(-1, 2);
    shiftY = (int8_t)random(-1, 1);
  }

  drawScreen();
  delay(200);
}
