/*
 * ZH-SOIL7 soil sensor test firmware for LaskaKit ESPlan
 * Copyright (C) 2026  LaskaKit s.r.o.
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 *
 * The LaskaKit name and logo are trademarks of LaskaKit s.r.o. and are
 * not covered by the GPL.
 */

/*
 * ZH-SOIL7 (7-in-1 soil sensor) test firmware for LaskaKit ESPlan
 *
 * ESPlan RS485 (WS3081 transceiver, hardware auto-direction, no DE pin needed):
 *   RX = GPIO36, TX = GPIO4
 *
 * Sensor wiring to the ESPlan RS485 terminal:
 *   Red    -> 12/24V IN/OUT   (sensor accepts 3.3 to 24 V)
 *   Black  -> GND
 *   Yellow -> A
 *   Green  -> B
 *   Brown / White are analog outputs on analog variants, leave unconnected.
 *
 * Sensor protocol (from datasheet): Modbus-RTU, 9600 8N1, default address 0x02.
 *   Holding registers 0x0000..0x0007 (FC 0x03):
 *     0 temperature  int16  /10  degC
 *     1 moisture     uint16 /10  %
 *     2 conductivity uint16      uS/cm
 *     3 salinity     uint16      (derived from EC, reference only)
 *     4 nitrogen     uint16      mg/kg (derived from EC, reference only)
 *     5 phosphorus   uint16      mg/kg (derived from EC, reference only)
 *     6 potassium    uint16      mg/kg (derived from EC, reference only)
 *     7 pH           uint16 /10
 *   Config registers (FC 0x10 write): 0x0080 address, 0x0087 working mode.
 *
 * Arduino IDE settings:
 *   Core:           "esp32" by Espressif Systems (Boards Manager), version 2.0.0 or newer
 *                   Compile-tested with 2.0.0, 2.0.9, 3.3.13 and 4.0.0.
 *                   The old 1.0.x series has not been tested.
 *   Board:          ESP32 Dev Module
 *   Upload speed:   921600 (lower it to 115200 if uploads fail)
 *   Serial Monitor: 115200 baud, line ending "Newline" or "Both NL & CR"
 *                   ("No line ending" will not work, commands are only run on Enter)
 *
 * Serial console commands (115200 baud, LF line ending):
 *   help             show commands
 *   read             one measurement now
 *   auto on|off      enable/disable periodic reading
 *   interval <ms>    periodic reading interval
 *   probe            try addresses 0x02, 0x01 and broadcast 0x00
 *   scan             scan addresses 1..247 (slow, about 2.5 min)
 *   use <addr>       talk to this address (decimal or 0x..)
 *   setaddr <addr>   write new address into the sensor
 *   mode <0|1|2>     write working mode (power cycle sensor afterwards)
 *   config           read config registers 0x80..0x84 and 0x87
 *   debug on|off     hex dump of every frame
 *   listen <s>       print every byte seen on the bus for <s> seconds (sniffer)
 */

#include <Arduino.h>

// ---------------- ESPlan hardware ----------------
static constexpr int PIN_RS485_RX = 36;
static constexpr int PIN_RS485_TX = 4;
HardwareSerial &RS485 = Serial1;

// ---------------- Sensor defaults ----------------
static constexpr uint32_t SENSOR_BAUD        = 9600;
static constexpr uint8_t  SENSOR_DEFAULT_ADDR = 0x02;
static constexpr uint16_t REG_DATA_START     = 0x0000;
static constexpr uint8_t  REG_DATA_COUNT     = 8;
static constexpr uint16_t REG_ADDRESS        = 0x0080;
static constexpr uint16_t REG_MODE           = 0x0087;

// Mode 1 needs >500 ms timeout, so 1000 ms covers all modes.
static constexpr uint32_t RESPONSE_TIMEOUT_MS = 1000;
static constexpr uint32_t SCAN_TIMEOUT_MS     = 600;
// Mode 2: first request wakes the sensor, second one 100..200 ms later returns data.
static constexpr uint32_t MODE2_WAKE_GAP_MS   = 150;

// ---------------- Runtime state ----------------
uint8_t  sensorAddr     = SENSOR_DEFAULT_ADDR;
bool     autoRead       = true;
bool     debugFrames    = false;
bool     echoReported   = false;
uint32_t readIntervalMs = 3000;
uint32_t lastReadMs     = 0;
uint32_t okCount = 0, failCount = 0;

enum class MbResult { OK, TIMEOUT, CRC_ERROR, EXCEPTION, BAD_FRAME };

struct SoilData {
  float temperatureC, moisturePct, ph;
  uint16_t ecUsCm, salinity, n, p, k;
};


const char *mbResultStr(MbResult r) {
  switch (r) {
    case MbResult::OK:        return "OK";
    case MbResult::TIMEOUT:   return "timeout (no reply)";
    case MbResult::CRC_ERROR: return "CRC error";
    case MbResult::EXCEPTION: return "Modbus exception";
    case MbResult::BAD_FRAME: return "malformed frame";
  }
  return "?";
}

// ---------------- Modbus RTU helpers ----------------
uint16_t crc16(const uint8_t *data, size_t len) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (uint8_t b = 0; b < 8; b++) {
      crc = (crc & 1) ? (crc >> 1) ^ 0xA001 : (crc >> 1);
    }
  }
  return crc;
}

void hexDump(const char *tag, const uint8_t *buf, size_t len) {
  Serial.printf("  %s [%u]:", tag, (unsigned)len);
  for (size_t i = 0; i < len; i++) Serial.printf(" %02X", buf[i]);
  Serial.println();
}

// Sends a frame (CRC appended here) and waits for a reply.
// expectedLen is the full normal reply length including CRC.
MbResult transact(uint8_t *req, size_t reqLenNoCrc, uint8_t *resp, size_t expectedLen,
                  size_t &rxLen, uint32_t timeoutMs) {
  uint16_t c = crc16(req, reqLenNoCrc);
  req[reqLenNoCrc]     = c & 0xFF;   // CRC low byte first
  req[reqLenNoCrc + 1] = c >> 8;
  size_t reqLen = reqLenNoCrc + 2;

  while (RS485.available()) RS485.read();  // drop stale bytes
  if (debugFrames) hexDump("TX", req, reqLen);
  RS485.write(req, reqLen);
  RS485.flush();

  // Receive into a larger buffer so a TX echo plus the real reply both fit
  uint8_t buf[128];
  rxLen = 0;
  bool echoChecked = false;
  uint32_t t0 = millis();
  uint32_t lastByte = 0;
  while (millis() - t0 < timeoutMs) {
    while (RS485.available() && rxLen < sizeof(buf)) {
      buf[rxLen++] = RS485.read();
      lastByte = millis();
    }
    // Some transceivers keep their receiver on while sending, so our own
    // request comes back first. Detect it once and drop it.
    if (!echoChecked && rxLen >= reqLen) {
      echoChecked = true;
      if (memcmp(buf, req, reqLen) == 0) {
        if (!echoReported) {
          Serial.println("  [info] transceiver echoes transmitted bytes, ignoring the echo");
          echoReported = true;
        }
        memmove(buf, buf + reqLen, rxLen - reqLen);
        rxLen -= reqLen;
        if (rxLen == 0) { lastByte = 0; continue; }
      }
    }
    if (rxLen >= 5 && (buf[1] & 0x80)) expectedLen = 5;  // exception reply
    if (rxLen >= expectedLen) break;
    // End of frame: silence after at least one byte
    if (rxLen > 0 && lastByte && millis() - lastByte > 20 &&
        (echoChecked || rxLen < reqLen)) break;
    delay(1);
  }
  if (rxLen > expectedLen) rxLen = expectedLen;
  memcpy(resp, buf, rxLen);

  if (debugFrames && rxLen) hexDump("RX", resp, rxLen);
  if (rxLen == 0) return MbResult::TIMEOUT;
  if (rxLen < 5) {
    if (!debugFrames) hexDump("RX (too short)", resp, rxLen);
    return MbResult::BAD_FRAME;
  }

  uint16_t got  = resp[rxLen - 2] | (resp[rxLen - 1] << 8);
  uint16_t calc = crc16(resp, rxLen - 2);
  if (got != calc) {
    if (!debugFrames) hexDump("RX (bad CRC)", resp, rxLen);
    return MbResult::CRC_ERROR;
  }
  if (resp[1] & 0x80) {
    Serial.printf("  exception code 0x%02X\n", resp[2]);
    return MbResult::EXCEPTION;
  }
  if (rxLen != expectedLen) {
    if (!debugFrames) hexDump("RX (wrong length)", resp, rxLen);
    return MbResult::BAD_FRAME;
  }
  return MbResult::OK;
}

// FC 0x03 read holding registers
MbResult readRegs(uint8_t addr, uint16_t start, uint8_t count, uint16_t *out,
                  uint32_t timeoutMs, uint8_t *respAddr) {
  uint8_t req[8] = {addr, 0x03, (uint8_t)(start >> 8), (uint8_t)start, 0x00, count};
  uint8_t resp[5 + 2 * 32];
  size_t rxLen;
  size_t expected = 5 + 2 * count;
  MbResult r = transact(req, 6, resp, expected, rxLen, timeoutMs);
  if (r != MbResult::OK) return r;
  if (resp[1] != 0x03 || resp[2] != 2 * count) return MbResult::BAD_FRAME;
  for (uint8_t i = 0; i < count; i++) out[i] = (resp[3 + 2 * i] << 8) | resp[4 + 2 * i];
  if (respAddr) *respAddr = resp[0];
  return MbResult::OK;
}

// Read with automatic retry, which also covers mode 2 (wake, then measure)
MbResult readRegsWithWake(uint8_t addr, uint16_t start, uint8_t count, uint16_t *out,
                          uint32_t timeoutMs, uint8_t *respAddr) {
  MbResult r = readRegs(addr, start, count, out, timeoutMs, respAddr);
  if (r == MbResult::TIMEOUT) {
    delay(MODE2_WAKE_GAP_MS);
    r = readRegs(addr, start, count, out, timeoutMs, respAddr);
  }
  return r;
}

// FC 0x10 write a single register (the format shown in the datasheet)
MbResult writeReg(uint8_t addr, uint16_t reg, uint16_t value) {
  uint8_t req[11] = {addr, 0x10, (uint8_t)(reg >> 8), (uint8_t)reg, 0x00, 0x01, 0x02,
                     (uint8_t)(value >> 8), (uint8_t)value};
  uint8_t resp[8];
  size_t rxLen;
  MbResult r = transact(req, 9, resp, 8, rxLen, RESPONSE_TIMEOUT_MS);
  if (r == MbResult::OK && resp[1] != 0x10) return MbResult::BAD_FRAME;
  return r;
}

// ---------------- Sensor logic ----------------
void decode(const uint16_t *reg, SoilData &d) {
  d.temperatureC = (int16_t)reg[0] / 10.0f;  // two's complement for negatives
  d.moisturePct  = reg[1] / 10.0f;
  d.ecUsCm       = reg[2];
  d.salinity     = reg[3];
  d.n            = reg[4];
  d.p            = reg[5];
  d.k            = reg[6];
  d.ph           = reg[7] / 10.0f;
}

const char *rangeFlag(bool ok) { return ok ? "" : "  <-- outside spec range"; }

void printData(const SoilData &d) {
  Serial.printf("  Temperature : %6.1f C%s\n", d.temperatureC,
                rangeFlag(d.temperatureC >= -40 && d.temperatureC <= 80));
  Serial.printf("  Moisture    : %6.1f %%%s\n", d.moisturePct,
                rangeFlag(d.moisturePct >= 0 && d.moisturePct <= 100));
  Serial.printf("  Conductivity: %6u uS/cm%s\n", d.ecUsCm, rangeFlag(d.ecUsCm <= 20000));
  Serial.printf("  pH          : %6.1f%s\n", d.ph, rangeFlag(d.ph >= 3 && d.ph <= 9));
  Serial.printf("  Salinity    : %6u        (estimated from EC)\n", d.salinity);
  Serial.printf("  N / P / K   : %u / %u / %u mg/kg (estimated from EC)\n", d.n, d.p, d.k);
}

bool readSensor() {
  uint16_t reg[REG_DATA_COUNT];
  uint32_t t0 = millis();
  MbResult r = readRegsWithWake(sensorAddr, REG_DATA_START, REG_DATA_COUNT, reg,
                                RESPONSE_TIMEOUT_MS, nullptr);
  uint32_t dt = millis() - t0;

  if (r != MbResult::OK) {
    failCount++;
    Serial.printf("[read] addr 0x%02X: %s (ok %lu / fail %lu)\n", sensorAddr, mbResultStr(r),
                  (unsigned long)okCount, (unsigned long)failCount);
    return false;
  }
  okCount++;
  SoilData d;
  decode(reg, d);
  Serial.printf("[read] addr 0x%02X OK in %lu ms (ok %lu / fail %lu)\n", sensorAddr,
                (unsigned long)dt, (unsigned long)okCount, (unsigned long)failCount);
  printData(d);
  return true;
}

// Tries the documented default, the common default and the broadcast address
bool probe() {
  const uint8_t candidates[] = {SENSOR_DEFAULT_ADDR, 0x01, 0x00};
  for (uint8_t a : candidates) {
    uint16_t reg[REG_DATA_COUNT];
    uint8_t replyAddr = 0;
    Serial.printf("[probe] trying 0x%02X ... ", a);
    MbResult r = readRegsWithWake(a, REG_DATA_START, REG_DATA_COUNT, reg,
                                  RESPONSE_TIMEOUT_MS, &replyAddr);
    if (r == MbResult::OK) {
      Serial.printf("reply from 0x%02X\n", replyAddr);
      if (a == 0x00) {
        Serial.println("[probe] sensor answers broadcast (only valid with ONE sensor on the bus)");
        // Use the real address if the reply carried one
        sensorAddr = replyAddr ? replyAddr : 0x00;
      } else {
        sensorAddr = a;
      }
      Serial.printf("[probe] using address 0x%02X\n", sensorAddr);
      return true;
    }
    Serial.println(mbResultStr(r));
  }
  Serial.println("[probe] no sensor found. Check wiring, power and A/B polarity, or run 'scan'.");
  return false;
}

void scan() {
  Serial.println("[scan] scanning 1..247, send any key to abort");
  int found = 0;
  for (int a = 1; a <= 247; a++) {
    if (Serial.available()) { while (Serial.available()) Serial.read(); Serial.println("[scan] aborted"); break; }
    uint16_t reg[REG_DATA_COUNT];
    if (readRegsWithWake(a, REG_DATA_START, REG_DATA_COUNT, reg, SCAN_TIMEOUT_MS, nullptr) == MbResult::OK) {
      Serial.printf("[scan] found sensor at 0x%02X (%d)\n", a, a);
      if (!found) sensorAddr = a;
      found++;
    }
    if (a % 25 == 0) Serial.printf("[scan] ... %d\n", a);
  }
  Serial.printf("[scan] done, %d device(s) found\n", found);
}

void readConfig() {
  uint16_t v[5];
  MbResult r = readRegsWithWake(sensorAddr, REG_ADDRESS, 5, v, RESPONSE_TIMEOUT_MS, nullptr);
  if (r == MbResult::OK) {
    Serial.printf("  0x80 address : %u\n", v[0]);
    Serial.printf("  0x81 baud    : %u (raw 0x%04X)\n", v[1], v[1]);
    Serial.printf("  0x82 parity  : %u\n", v[2]);
    Serial.printf("  0x83 databits: %u\n", v[3]);
    Serial.printf("  0x84 stopbits: %u\n", v[4]);
  } else {
    Serial.printf("  0x80..0x84 not readable: %s\n", mbResultStr(r));
  }
  uint16_t mode;
  r = readRegsWithWake(sensorAddr, REG_MODE, 1, &mode, RESPONSE_TIMEOUT_MS, nullptr);
  if (r == MbResult::OK) Serial.printf("  0x87 mode    : %u\n", mode);
  else Serial.printf("  0x87 not readable: %s\n", mbResultStr(r));
}

// Passive bus sniffer: prints whatever arrives, grouped into frames by silence.
// Useful to check the ESPlan receive path while another master talks on the bus.
void listen(uint32_t seconds) {
  bool wasAuto = autoRead;
  autoRead = false;
  Serial.printf("[listen] %lu s, sending nothing. Any key stops.\n", (unsigned long)seconds);
  while (RS485.available()) RS485.read();
  uint32_t t0 = millis(), lastByte = 0, total = 0;
  bool inFrame = false;
  while (millis() - t0 < seconds * 1000UL) {
    if (Serial.available()) { while (Serial.available()) Serial.read(); break; }
    while (RS485.available()) {
      if (!inFrame) { Serial.printf("  %6lu ms:", (unsigned long)(millis() - t0)); inFrame = true; }
      Serial.printf(" %02X", RS485.read());
      lastByte = millis();
      total++;
    }
    if (inFrame && millis() - lastByte > 20) { Serial.println(); inFrame = false; }
    delay(1);
  }
  if (inFrame) Serial.println();
  Serial.printf("[listen] done, %lu byte(s) received\n", (unsigned long)total);
  autoRead = wasAuto;
  lastReadMs = millis();
}

// ---------------- Console ----------------
long parseNum(const String &s) { return strtol(s.c_str(), nullptr, 0); }  // dec or 0x..

void printHelp() {
  Serial.println(
      "Commands:\n"
      "  read | auto on|off | interval <ms> | probe | scan\n"
      "  use <addr> | setaddr <addr> | mode <0|1|2> | config | debug on|off\n"
      "  listen <seconds> | help");
}

void handleCommand(String line) {
  line.trim();
  if (!line.length()) return;
  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp);
  String arg = sp < 0 ? "" : line.substring(sp + 1);
  arg.trim();
  cmd.toLowerCase();

  if (cmd == "help") printHelp();
  else if (cmd == "read") readSensor();
  else if (cmd == "probe") probe();
  else if (cmd == "scan") scan();
  else if (cmd == "config") readConfig();
  else if (cmd == "listen") listen(arg.length() ? parseNum(arg) : 10);
  else if (cmd == "auto") { autoRead = (arg == "on"); Serial.printf("auto read %s\n", autoRead ? "on" : "off"); }
  else if (cmd == "debug") { debugFrames = (arg == "on"); Serial.printf("debug %s\n", debugFrames ? "on" : "off"); }
  else if (cmd == "interval") {
    long ms = parseNum(arg);
    if (ms >= 500) { readIntervalMs = ms; Serial.printf("interval %ld ms\n", ms); }
    else Serial.println("interval must be >= 500 ms");
  }
  else if (cmd == "use") {
    long a = parseNum(arg);
    if (a >= 0 && a <= 247) { sensorAddr = a; Serial.printf("using address 0x%02X\n", sensorAddr); }
    else Serial.println("address must be 0..247");
  }
  else if (cmd == "setaddr") {
    long a = parseNum(arg);
    if (a < 1 || a > 247) { Serial.println("address must be 1..247"); return; }
    MbResult r = writeReg(sensorAddr, REG_ADDRESS, (uint16_t)a);
    Serial.printf("setaddr 0x%02X -> 0x%02lX: %s\n", sensorAddr, a, mbResultStr(r));
    if (r == MbResult::OK) sensorAddr = a;
  }
  else if (cmd == "mode") {
    long m = parseNum(arg);
    if (m < 0 || m > 2) { Serial.println("mode must be 0, 1 or 2"); return; }
    MbResult r = writeReg(sensorAddr, REG_MODE, (uint16_t)m);
    Serial.printf("mode -> %ld: %s\n", m, mbResultStr(r));
    if (r == MbResult::OK) Serial.println("Power cycle the sensor for the new mode to take effect.");
  }
  else Serial.println("unknown command, type 'help'");
}

// ---------------- Arduino entry points ----------------
void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== ZH-SOIL7 test on LaskaKit ESPlan ===");
  Serial.printf("RS485: RX=GPIO%d TX=GPIO%d, %lu 8N1\n", PIN_RS485_RX, PIN_RS485_TX,
                (unsigned long)SENSOR_BAUD);

  RS485.begin(SENSOR_BAUD, SERIAL_8N1, PIN_RS485_RX, PIN_RS485_TX);
  delay(1000);  // let the sensor boot

  probe();
  readConfig();
  printHelp();
  lastReadMs = millis();
}

void loop() {
  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') { handleCommand(line); line = ""; }
    else line += c;
  }

  if (autoRead && millis() - lastReadMs >= readIntervalMs) {
    lastReadMs = millis();
    readSensor();
  }
}
