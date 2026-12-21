/*
  HUMIDIFIER (the "hub")
  ----------------------
  Board : ESP32 DevKitC (ESP32-WROOM-32)   Arduino IDE board: "ESP32 Dev Module"
  Libs  : U8g2 (olikraus)  — everything else is built into the ESP32 core

  Type  : EVAPORATIVE (fan pulls air through a wet wick). Quiet, no white dust,
          can't over-humidify much, and nothing gets hot.

  Wiring (see README for the full diagram):
    OLED 2.42" SSD1309 (I2C)  SDA->GPIO21  SCL->GPIO22  VCC->3V3  GND->GND
    Fan MOSFET module   SIG->GPIO25   (12 V fan on the module's output)
    UV-C MOSFET module  SIG->GPIO26   (UV LED power ALSO goes through lid reed switch #1)
    Lid reed switch #2  GPIO27 <-> GND   (closed = lid on)
    Water sensor XKC-Y25-NPN  OUT->GPIO33 (+10k pull-up to 3V3), VCC->5V, GND
    Touch pad "+"  -> GPIO4   (copper tape inside the shell)
    Touch pad "-"  -> GPIO15

  Brain:
    - receives humidity from the 3 hygrostats over ESP-NOW
    - averages them (ignores a sensor that is way off from the others)
    - runs the fan when avg < target, stops when avg > target (with a dead band)
    - emails you when the water is low / a sensor dies / time to clean the wick
    - runs the UV-C LED in the tank on a schedule, ONLY when the lid is on
*/
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <esp_now.h>
#include <esp_wifi.h>
#include <Wire.h>
#include <U8g2lib.h>
#include <Preferences.h>
#include <base64.h>
#include <time.h>
#include "protocol.h"

// ============================ CONFIG ============================
#define WIFI_SSID          "YourHomeWiFi"
#define WIFI_PASS          "your-wifi-password"

// Use a SEPARATE Gmail account just for the humidifier (the password is stored on the chip).
// That account needs 2-Step Verification ON, then make an "App password" for it.
#define SMTP_USER          "your.humidifier.bot@gmail.com"
#define SMTP_APP_PASSWORD  "abcdabcdabcdabcd"          // 16 letters, no spaces
#define ALERT_TO           "you@example.com"           // where the alerts go

#define TZ_INFO            "PST8PDT,M3.2.0,M11.1.0"     // California time

#define DEFAULT_TARGET     35      // % RH
#define TARGET_MIN         30
#define TARGET_MAX         50
#define START_BELOW        2.0f    // start when avg <= target - 2
#define STOP_ABOVE         1.0f    // stop  when avg >= target + 1
#define SAFETY_MAX_RH      60.0f   // any single sensor above this -> stop right away
#define MIN_RUN_MS         (2UL * 60 * 1000)   // no rapid on/off
#define MIN_REST_MS        (2UL * 60 * 1000)

#define FAN_MIN_PCT        40      // below ~40% some fans stall or click
#define FAN_MAX_PCT        100
#define FAN_NIGHT_MAX_PCT  55      // whisper mode at night
#define NIGHT_START_HOUR   21
#define NIGHT_END_HOUR     7

#define UV_RUN_MIN         10      // minutes per UV cycle
#define UV_EVERY_HOURS     4       // + one cycle every time the lid goes back on

#define WICK_REMIND_HOURS  300     // fan run-hours between "clean tank / rinse wick" emails

#define WATER_PRESENT_LEVEL LOW    // XKC-Y25-NPN: LOW when it sees water. Flip if yours is opposite.
#define NODE_TIMEOUT_MS    90000UL
#define OFFLINE_ALERT_MS   (15UL * 60 * 1000)
#define REFILL_REMIND_MS   (6UL * 3600 * 1000)

#define PIN_SDA     21
#define PIN_SCL     22
#define PIN_FAN     25
#define PIN_UV      26
#define PIN_LID     27
#define PIN_WATER   33
#define PIN_TOUCH_UP   4
#define PIN_TOUCH_DOWN 15
// ================================================================

#define NUM_NODES 3

U8G2_SSD1309_128X64_NONAME0_F_HW_I2C oled(U8G2_R0, U8X8_PIN_NONE);
Preferences prefs;

static const uint8_t BCAST[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;

struct NodeData {
  float rh = NAN, tempC = NAN;
  uint32_t lastMs = 0;
  bool everSeen = false;
  bool offlineAlerted = false;
};
NodeData nodes[NUM_NODES + 1];   // index 1..3

// --- live state ---
uint8_t  target = DEFAULT_TARGET;
float    avgRh = NAN, maxRh = NAN;
uint8_t  onlineMask = 0;
uint8_t  state = ST_NO_SENSORS;
bool     running = false;
uint8_t  fanPct = 0;
uint32_t lastChange = 0;

bool     lidClosed = true, lidRaw = true;
uint32_t lidRawSince = 0;
bool     waterOk = true, waterRaw = true;
uint32_t waterRawSince = 0;

bool     uvOn = false;
uint32_t uvUntil = 0, lastUvStart = 0;

uint32_t fanRunMs = 0, fanHoursSaved = 0;   // wick timer
uint32_t lastTick = 0, lastStatusTx = 0, lastShift = 0;
int8_t   shiftX = 0, shiftY = 0;

// --- alerts ---
bool     refillPending = false;
uint32_t lastRefillMail = 0;
bool     wickPending = false;

// --- touch ---
uint16_t touchBaseUp = 0, touchBaseDown = 0;
uint32_t lastTouchStep = 0, showTargetUntil = 0, targetDirtySince = 0;
bool     targetDirty = false;

// =============================================================
// ESP-NOW
// =============================================================
void onRecv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  if (len != (int)sizeof(ReadingMsg)) return;
  ReadingMsg m;
  memcpy(&m, data, sizeof(m));
  if (m.magic != HUMI_MAGIC || m.type != MSG_READING) return;
  if (m.nodeId < 1 || m.nodeId > NUM_NODES) return;
  if (!(m.rh >= 0.0f && m.rh <= 100.0f)) return;      // also rejects NAN
  portENTER_CRITICAL_ISR(&mux);
  nodes[m.nodeId].rh = m.rh;
  nodes[m.nodeId].tempC = m.tempC;
  nodes[m.nodeId].lastMs = millis();
  nodes[m.nodeId].everSeen = true;
  portEXIT_CRITICAL_ISR(&mux);
}

void sendStatus() {
  StatusMsg s;
  s.magic = HUMI_MAGIC;
  s.type = MSG_STATUS;
  s.target = target;
  s.avg = avgRh;
  s.state = state;
  struct tm t;
  s.night = (getLocalTime(&t, 0) && (t.tm_hour >= NIGHT_START_HOUR || t.tm_hour < NIGHT_END_HOUR)) ? 1 : 0;
  s.onlineMask = onlineMask;
  esp_now_send(BCAST, (const uint8_t *)&s, sizeof(s));
}

// =============================================================
// Email (Gmail SMTP over SSL, port 465)
// =============================================================
int smtpReadCode(WiFiClientSecure &c) {
  uint32_t deadline = millis() + 10000;
  String line;
  while ((int32_t)(deadline - millis()) > 0) {
    while (c.available()) {
      char ch = (char)c.read();
      if (ch == '\n') {
        if (line.length() >= 4 && line[3] == '-') { line = ""; continue; }  // multi-line reply
        return line.substring(0, 3).toInt();
      }
      if (ch != '\r') line += ch;
    }
    delay(5);
  }
  return -1;
}

bool smtpStep(WiFiClientSecure &c, const String &cmd, int expect, const char *label) {
  if (cmd.length()) c.print(cmd + "\r\n");
  int code = smtpReadCode(c);
  if (code != expect) {
    Serial.printf("SMTP step %s failed: got %d, wanted %d\n", label, code, expect);
    return false;
  }
  return true;
}

String statusText() {
  String s = "Average humidity: " + (isnan(avgRh) ? String("unknown") : String(avgRh, 1) + "%") +
             "\nTarget: " + String(target) + "%\n";
  for (int i = 1; i <= NUM_NODES; i++) {
    NodeData n;
    portENTER_CRITICAL(&mux); n = nodes[i]; portEXIT_CRITICAL(&mux);
    bool online = n.everSeen && (millis() - n.lastMs < NODE_TIMEOUT_MS);
    s += "Sensor " + String(i) + ": " + (online ? String(n.rh, 1) + "%" : String("offline")) + "\n";
  }
  return s;
}

bool sendEmail(const String &subject, const String &body) {
  if (WiFi.status() != WL_CONNECTED) return false;
  WiFiClientSecure c;
  c.setInsecure();   // skips certificate check; see README "Security" note
  if (!c.connect("smtp.gmail.com", 465)) { Serial.println("SMTP connect failed"); return false; }
  bool ok =
      smtpStep(c, "", 220, "greeting") &&
      smtpStep(c, "EHLO humidifier", 250, "EHLO") &&
      smtpStep(c, "AUTH LOGIN", 334, "AUTH") &&
      smtpStep(c, base64::encode(String(SMTP_USER)), 334, "user") &&
      smtpStep(c, base64::encode(String(SMTP_APP_PASSWORD)), 235, "password") &&
      smtpStep(c, "MAIL FROM:<" SMTP_USER ">", 250, "MAIL FROM") &&
      smtpStep(c, "RCPT TO:<" ALERT_TO ">", 250, "RCPT TO") &&
      smtpStep(c, "DATA", 354, "DATA");
  if (ok) {
    c.print("From: Humidifier <" SMTP_USER ">\r\n");
    c.print("To: <" ALERT_TO ">\r\n");
    c.print("Subject: " + subject + "\r\n");
    c.print("Content-Type: text/plain; charset=UTF-8\r\n\r\n");
    String b = body + "\n\n" + statusText();
    b.replace("\n", "\r\n");
    c.print(b);
    ok = smtpStep(c, "\r\n.", 250, "send");
  }
  smtpStep(c, "QUIT", 221, "QUIT");
  c.stop();
  Serial.printf("Email '%s': %s\n", subject.c_str(), ok ? "sent" : "FAILED");
  return ok;
}

// =============================================================
// Sensors -> average
// =============================================================
void computeAverage() {
  float v[NUM_NODES];
  int n = 0;
  uint8_t mask = 0;
  float mx = NAN;
  uint32_t now = millis();
  for (int i = 1; i <= NUM_NODES; i++) {
    NodeData d;
    portENTER_CRITICAL(&mux); d = nodes[i]; portEXIT_CRITICAL(&mux);
    if (d.everSeen && now - d.lastMs < NODE_TIMEOUT_MS) {
      v[n++] = d.rh;
      mask |= (1 << (i - 1));
      if (isnan(mx) || d.rh > mx) mx = d.rh;
    }
  }
  onlineMask = mask;
  maxRh = mx;
  if (n == 0) { avgRh = NAN; return; }

  // With 3 sensors: drop any that is >10% away from the middle one (e.g. one
  // sitting next to the shower or the humidifier outlet), then average the rest.
  float sum = 0; int used = 0;
  if (n == 3) {
    float a = v[0], b = v[1], c = v[2], med;
    if ((a <= b && b <= c) || (c <= b && b <= a)) med = b;
    else if ((b <= a && a <= c) || (c <= a && a <= b)) med = a;
    else med = c;
    for (int i = 0; i < n; i++) if (fabsf(v[i] - med) <= 10.0f) { sum += v[i]; used++; }
  } else {
    for (int i = 0; i < n; i++) { sum += v[i]; used++; }
  }
  avgRh = sum / used;
}

// =============================================================
// Inputs (debounced)
// =============================================================
void readInputs() {
  uint32_t now = millis();
  bool l = digitalRead(PIN_LID) == LOW;              // reed closed = lid on
  if (l != lidRaw) { lidRaw = l; lidRawSince = now; }
  if (lidRaw != lidClosed && now - lidRawSince > 300) {
    lidClosed = lidRaw;
    if (lidClosed) {                                  // lid just went back on: sanitize the new water
      lastUvStart = now;
      uvUntil = now + UV_RUN_MIN * 60000UL;
    }
  }

  bool w = digitalRead(PIN_WATER) == WATER_PRESENT_LEVEL;
  if (w != waterRaw) { waterRaw = w; waterRawSince = now; }
  if (waterRaw != waterOk && now - waterRawSince > 5000) {   // 5 s: ignore sloshing
    waterOk = waterRaw;
    if (!waterOk) { refillPending = true; lastRefillMail = 0; }
    else refillPending = false;
  }
}

bool touched(uint8_t pin, uint16_t base) {
  return base > 0 && touchRead(pin) < base * 0.75f;   // ESP32: value DROPS when touched
}

void handleTouch() {
  uint32_t now = millis();
  bool up = touched(PIN_TOUCH_UP, touchBaseUp);
  bool down = touched(PIN_TOUCH_DOWN, touchBaseDown);
  if ((up ^ down) && now - lastTouchStep > 400) {
    lastTouchStep = now;
    if (now < showTargetUntil) {                       // first tap only shows the target
      if (up && target < TARGET_MAX) target++;
      if (down && target > TARGET_MIN) target--;
      targetDirty = true;
      targetDirtySince = now;
    }
    showTargetUntil = now + 3000;
  }
  if (targetDirty && now - targetDirtySince > 3000) { // save after you stop tapping
    prefs.putUChar("target", target);
    targetDirty = false;
  }
}

// =============================================================
// Control
// =============================================================
void setFan(uint8_t pct) {
  fanPct = pct;
  ledcWrite(PIN_FAN, (uint32_t)pct * 255 / 100);
}

bool isNight() {
  struct tm t;
  if (!getLocalTime(&t, 0)) return false;
  return t.tm_hour >= NIGHT_START_HOUR || t.tm_hour < NIGHT_END_HOUR;
}

void setRunning(bool r) {
  if (r != running) { running = r; lastChange = millis(); }
}

void updateControl() {
  uint32_t now = millis();

  if (!lidClosed)            { state = ST_LID_OPEN;   setRunning(false); }
  else if (!waterOk)         { state = ST_REFILL;     setRunning(false); }
  else if (isnan(avgRh))     { state = ST_NO_SENSORS; setRunning(false); }
  else {
    if (maxRh >= SAFETY_MAX_RH) {
      setRunning(false);                               // safety beats the minimum run time
    } else if (!running && avgRh <= target - START_BELOW && now - lastChange >= MIN_REST_MS) {
      setRunning(true);
    } else if (running && avgRh >= target + STOP_ABOVE && now - lastChange >= MIN_RUN_MS) {
      setRunning(false);
    }
    state = running ? ST_HUMIDIFYING : ST_IDLE;
  }

  uint8_t pct = 0;
  if (running) {
    // further below target -> faster fan
    float p = FAN_MIN_PCT + (target - avgRh) * 12.0f;
    float cap = isNight() ? FAN_NIGHT_MAX_PCT : FAN_MAX_PCT;
    pct = (uint8_t)constrain(p, (float)FAN_MIN_PCT, cap);
  }
  setFan(pct);

  // UV-C: scheduled cycles, only with the lid on (the reed switch in the LED's
  // power line enforces this in hardware too, in case the code ever has a bug)
  if (lidClosed && now - lastUvStart >= UV_EVERY_HOURS * 3600000UL) {
    lastUvStart = now;
    uvUntil = now + UV_RUN_MIN * 60000UL;
  }
  uvOn = lidClosed && (int32_t)(uvUntil - now) > 0;
  digitalWrite(PIN_UV, uvOn ? HIGH : LOW);
}

void updateAlerts() {
  uint32_t now = millis();

  if (refillPending && (lastRefillMail == 0 || now - lastRefillMail > REFILL_REMIND_MS)) {
    if (sendEmail("Humidifier: please refill the water",
                  "The water tank is low, so the humidifier has paused.\n"
                  "Refill it with distilled or filtered water and put the lid back on.\n"
                  "It will restart (and run a UV clean) on its own."))
      lastRefillMail = now;
    else
      lastRefillMail = now - REFILL_REMIND_MS + 60000;  // retry in 1 min
  }

  for (int i = 1; i <= NUM_NODES; i++) {
    NodeData d;
    portENTER_CRITICAL(&mux); d = nodes[i]; portEXIT_CRITICAL(&mux);
    if (!d.everSeen) continue;
    bool offline = now - d.lastMs > OFFLINE_ALERT_MS;
    if (offline && !d.offlineAlerted) {
      if (sendEmail("Humidifier: sensor " + String(i) + " is offline",
                    "Sensor " + String(i) + " hasn't reported for 15 minutes.\n"
                    "Check that it's plugged in. The humidifier keeps working with the other sensors.")) {
        portENTER_CRITICAL(&mux); nodes[i].offlineAlerted = true; portEXIT_CRITICAL(&mux);
      }
    } else if (!offline && d.offlineAlerted) {
      portENTER_CRITICAL(&mux); nodes[i].offlineAlerted = false; portEXIT_CRITICAL(&mux);
    }
  }

  if (wickPending) {
    if (sendEmail("Humidifier: time to clean",
                  "The fan has run " + String(WICK_REMIND_HOURS) + " hours since the last reminder.\n"
                  "Empty the tank, scrub it with white vinegar, rinse, and rinse or replace the wick.\n"
                  "The UV light slows mold down but does not reach the wick."))
      wickPending = false;
  }
}

void trackFanHours(uint32_t dt) {
  if (fanPct > 0) fanRunMs += dt;
  while (fanRunMs >= 3600000UL) {
    fanRunMs -= 3600000UL;
    fanHoursSaved++;
    if (fanHoursSaved >= WICK_REMIND_HOURS) { fanHoursSaved = 0; wickPending = true; }
    prefs.putUInt("fanHours", fanHoursSaved);   // saved once per run-hour (flash-friendly)
  }
}

// =============================================================
// Display
// =============================================================
void drawDrop(int x, int y, bool filled) {      // x,y = center of the round bottom
  if (filled) { oled.drawDisc(x, y, 4); oled.drawTriangle(x - 4, y - 1, x + 4, y - 1, x, y - 9); }
  else        { oled.drawCircle(x, y, 4); oled.drawLine(x - 4, y - 1, x, y - 9); oled.drawLine(x + 4, y - 1, x, y - 9); }
}

void drawScreen() {
  bool night = isNight();
  oled.setContrast(night ? 1 : 80);
  oled.clearBuffer();
  const int ox = shiftX, oy = shiftY;
  char buf[24];

  if (millis() < showTargetUntil) {               // target-adjust screen
    oled.setFont(u8g2_font_helvR08_tr);
    oled.drawStr(2 + ox, 9 + oy, "SET TARGET");
    snprintf(buf, sizeof(buf), "%u", target);
    oled.setFont(u8g2_font_logisoso38_tn);
    int w = oled.getStrWidth(buf), x = (128 - w - 14) / 2;
    oled.drawStr(x + ox, 54 + oy, buf);
    oled.setFont(u8g2_font_helvB10_tr);
    oled.drawStr(x + w + 3 + ox, 28 + oy, "%");
    oled.setFont(u8g2_font_helvR08_tr);
    oled.drawStr(2 + ox, 63 + oy, "-");
    oled.drawStr(122 + ox, 63 + oy, "+");
    oled.sendBuffer();
    return;
  }

  // top: state (left), sensor dots (right)
  const char *label = "IDLE";
  switch (state) {
    case ST_HUMIDIFYING: label = "HUMIDIFYING"; break;
    case ST_REFILL:      label = "REFILL WATER"; break;
    case ST_NO_SENSORS:  label = "NO SENSORS"; break;
    case ST_LID_OPEN:    label = "LID OFF"; break;
  }
  oled.setFont(u8g2_font_helvR08_tr);
  if (state == ST_REFILL) {                        // the one thing that should grab attention
    int w = oled.getStrWidth(label);
    oled.drawRBox(0 + ox, 0 + oy, w + 6, 11, 2);
    oled.setDrawColor(0);
    oled.drawStr(3 + ox, 9 + oy, label);
    oled.setDrawColor(1);
  } else {
    oled.drawStr(2 + ox, 9 + oy, label);
  }
  for (int i = 0; i < NUM_NODES; i++) {
    int x = 107 + i * 8 + ox, y = 5 + oy;
    if (onlineMask & (1 << i)) oled.drawDisc(x, y, 2); else oled.drawCircle(x, y, 2);
  }

  // middle: big average
  if (isnan(avgRh)) strcpy(buf, "--"); else snprintf(buf, sizeof(buf), "%d", (int)lroundf(avgRh));
  oled.setFont(u8g2_font_logisoso38_tn);
  int w = oled.getStrWidth(buf), x = (128 - w - 14) / 2;
  oled.drawStr(x + ox, 53 + oy, buf);
  oled.setFont(u8g2_font_helvB10_tr);
  oled.drawStr(x + w + 3 + ox, 27 + oy, "%");

  // bottom: target (left), fan / UV / water (right)
  oled.setFont(u8g2_font_helvR08_tr);
  snprintf(buf, sizeof(buf), "set %u%%", target);
  oled.drawStr(2 + ox, 63 + oy, buf);
  int rx = 124 + ox;
  drawDrop(rx - 1, 59 + oy, waterOk);
  rx -= 12;
  if (uvOn) { oled.drawStr(rx - oled.getStrWidth("UV"), 63 + oy, "UV"); rx -= 18; }
  if (fanPct > 0) {                                // 3 little bars = fan speed
    int bars = fanPct >= 85 ? 3 : (fanPct >= 60 ? 2 : 1);
    for (int i = 0; i < 3; i++) {
      int h = 3 + i * 2, bx = rx - 12 + i * 4;
      if (i < bars) oled.drawBox(bx, 63 + oy - h, 3, h); else oled.drawFrame(bx, 63 + oy - h, 3, h);
    }
  }
  oled.sendBuffer();
}

// =============================================================
// Setup / loop
// =============================================================
uint16_t touchBaseline(uint8_t pin) {
  uint32_t s = 0;
  for (int i = 0; i < 16; i++) { s += touchRead(pin); delay(5); }
  return s / 16;
}

void setup() {
  Serial.begin(115200);

  pinMode(PIN_UV, OUTPUT);  digitalWrite(PIN_UV, LOW);     // UV off first thing
  ledcAttach(PIN_FAN, 25000, 8);                          // 25 kHz = silent PWM
  setFan(0);
  pinMode(PIN_LID, INPUT_PULLUP);
  pinMode(PIN_WATER, INPUT_PULLUP);                       // + external 10k to 3V3

  Wire.begin(PIN_SDA, PIN_SCL);
  oled.begin();
  oled.setContrast(80);

  prefs.begin("humi", false);
  target = constrain(prefs.getUChar("target", DEFAULT_TARGET), TARGET_MIN, TARGET_MAX);
  fanHoursSaved = prefs.getUInt("fanHours", 0);

  touchBaseUp = touchBaseline(PIN_TOUCH_UP);
  touchBaseDown = touchBaseline(PIN_TOUCH_DOWN);

  lidRaw = lidClosed = digitalRead(PIN_LID) == LOW;
  waterRaw = waterOk = digitalRead(PIN_WATER) == WATER_PRESENT_LEVEL;
  if (!waterOk) refillPending = true;

  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  uint32_t t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 15000) delay(250);
  Serial.printf("WiFi %s, channel %d\n", WiFi.status() == WL_CONNECTED ? "connected" : "NOT connected",
                WiFi.channel());
  configTzTime(TZ_INFO, "pool.ntp.org", "time.nist.gov");

  if (esp_now_init() != ESP_OK) { Serial.println("ESP-NOW init failed"); ESP.restart(); }
  esp_now_register_recv_cb(onRecv);
  esp_now_peer_info_t peer = {};
  memcpy(peer.peer_addr, BCAST, 6);
  peer.channel = 0;
  peer.encrypt = false;
  esp_now_add_peer(&peer);

  lastTick = millis();
}

void loop() {
  uint32_t now = millis();
  uint32_t dt = now - lastTick;

  readInputs();
  handleTouch();

  if (dt >= 1000) {
    lastTick = now;
    computeAverage();
    updateControl();
    trackFanHours(dt);
    updateAlerts();          // may block a few seconds while an email sends
  }

  if (now - lastStatusTx >= 5000) { lastStatusTx = now; sendStatus(); }

  if (now - lastShift > 60000) {   // anti burn-in
    lastShift = now;
    shiftX = (int8_t)random(-1, 2);
    shiftY = (int8_t)random(-1, 1);
  }

  drawScreen();
  delay(50);
}
