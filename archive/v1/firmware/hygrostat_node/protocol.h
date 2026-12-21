// protocol.h — shared message format between the 3 hygrostats and the humidifier.
// Keep this file IDENTICAL in both sketch folders.
#pragma once
#include <stdint.h>

#define HUMI_MAGIC 0x48554D31UL  // "HUM1" — ignores packets from other ESP-NOW gadgets

enum : uint8_t { MSG_READING = 1, MSG_STATUS = 2 };

// Hygrostat -> humidifier, every few seconds
struct __attribute__((packed)) ReadingMsg {
  uint32_t magic;
  uint8_t  type;    // MSG_READING
  uint8_t  nodeId;  // 1..3
  uint16_t seq;
  float    rh;      // % relative humidity (already calibrated)
  float    tempC;
};

// Humidifier -> all hygrostats (broadcast), so every screen shows the same info
enum : uint8_t { ST_IDLE = 0, ST_HUMIDIFYING = 1, ST_REFILL = 2, ST_NO_SENSORS = 3, ST_LID_OPEN = 4 };

struct __attribute__((packed)) StatusMsg {
  uint32_t magic;
  uint8_t  type;        // MSG_STATUS
  uint8_t  target;      // target %RH
  float    avg;         // averaged %RH (NAN if unknown)
  uint8_t  state;       // ST_*
  uint8_t  night;       // 1 = dim screens
  uint8_t  onlineMask;  // bit0 = node1, bit1 = node2, bit2 = node3
};
