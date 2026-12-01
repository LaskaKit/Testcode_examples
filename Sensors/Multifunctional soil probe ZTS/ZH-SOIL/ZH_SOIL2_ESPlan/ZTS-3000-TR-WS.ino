/*
 * Soil temperature + moisture sensor (2-in-1, RS485) test firmware for LaskaKit ESPlan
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
 * Product: Multifunkční půdní sonda ZTS-3000-TR-WS-N01, teplota a vlhkost RS485
 *          https://www.laskakit.cz/multifunkcni-pudni-sonda-zts-3000-tr-ws-n01--teplota-a-vlhkost-rs485/
 * Board:   LaskaKit ESPlan ESP32 LAN8720A RS485 PoE
 *          https://www.laskakit.cz/laskakit-esplan-esp32-lan8720a-max485-poe/
 *
 * ESPlan RS485 (hardware auto-direction, no DE pin needed):
 *   RX = GPIO36, TX = GPIO4
 *
 * Sensor wiring to the ESPlan RS485 terminal:
 *   Red    -> 12/24V IN/OUT   (sensor accepts 3.3 to 24 V)
 *   Black  -> GND
 *   Yellow -> A
 *   Green  -> B
 *   (Older units with brown/blue wires: brown = supply +, blue = B.)
 *
 * The sketch knows two protocol variants and finds the right one by itself:
 *
 *   NEW  (current units, "Soil Multi-parameter Sensor Manual V2.2"):
 *        Modbus-RTU 9600 8N1, default address 0x02
 *        reg 0x0000 temperature (int16 /10 degC), reg 0x0001 moisture (/10 %)
 *        config: 0x0080 address, 0x0087 working mode (write with FC 0x10)
 *
 *   OLD  (older units, ZTS-3000 / RS-WS-N01-TR manual):
 *        Modbus-RTU 4800 8N1, default address 0x01
 *        reg 0x0000 moisture (/10 %), reg 0x0001 temperature (int16 /10 degC)
 *        config: 0x07D0 address, 0x07D1 baud rate (write with FC 0x06)
 *
 *   Only the two registers that a 2-in-1 sensor has are requested, so the
 *   same code also works if the sensor rejects a longer read.
 *
 * Arduino IDE settings:
 *   Core:           "esp32" by Espressif Systems (Boards Manager), version 2.0.0 or newer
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
 *   probe            find the sensor (NEW protocol first, then OLD)
 *   proto new|old    force the protocol variant (also sets the baud rate)
 *   scan             scan addresses 1..247 with the current protocol (slow)
 *   use <addr>       talk to this address (decimal or 0x..)
 *   setaddr <addr>   write new address into the sensor
 *   mode <0|1|2>     write working mode, NEW protocol only (power cycle sensor afterwards)
 *   config           read config registers
 *   debug on|off     hex dump of every frame
 *   listen <s>       print every byte seen on the bus for <s> seconds (sniffer)
 */

#include <Arduino.h>

// ---------------- ESPlan hardware ----------------
static constexpr int PIN_RS485_RX = 36;
static constexpr int PIN_RS485_TX = 4;
HardwareSerial &RS485 = Serial1;

// ---------------- Protocol variants ----------------
struct Protocol {
  const char *name;
  uint32_t baud;
  uint8_t  defaultAddr;
  uint8_t  regTemperature;   // register index within the 2-register block
  uint8_t  regMoisture;
  uint16_t regAddress;       // device address register
  uint16_t regBaud;          // baud rate register
  bool     writeWithFc10;    // true: FC 0x10 (NEW), false: FC 0x06 (OLD)
  bool     hasModes;         // working mode register 0x0087
};

static const Protocol PROTO_NEW = {"NEW (V2.2, 9600 Bd)", 9600, 0x02, 0, 1, 0x0080, 0x0081, true,  true};
static const Protocol PROTO_OLD = {"OLD (4800 Bd)",       4800, 0x01, 1, 0, 0x07D0, 0x07D1, false, false};

static constexpr uint16_t REG_DATA_START = 0x0000;
static constexpr uint8_t  REG_DATA_COUNT = 2;
static constexpr uint16_t REG_MODE       = 0x0087;

// Mode 1 needs >500 ms timeout, so 1000 ms covers all modes.
static constexpr uint32_t RESPONSE_TIMEOUT_MS = 1000;
static constexpr uint32_t SCAN_TIMEOUT_MS     = 600;
// Mode 2: first request wakes the sensor, second one 100..200 ms later returns data.
static constexpr uint32_t MODE2_WAKE_GAP_MS   = 150;

// ---------------- Runtime state ----------------
const Protocol *proto   = &PROTO_NEW;
uint8_t  sensorAddr     = PROTO_NEW.defaultAddr;
bool     autoRead       = true;
bool     debugFrames    = false;
bool     echoReported   = false;
uint32_t readIntervalMs = 3000;
uint32_t lastReadMs     = 0;
uint32_t okCount = 0, failCount = 0;

enum class MbResult { OK, TIMEOUT, CRC_ERROR, EXCEPTION, BAD_FRAME };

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

void setProtocol(const Protocol &p) {
  proto = &p;
  RS485.updateBaudRate(p.baud);
  delay(20);
  while (RS485.available()) RS485.read();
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
  bool echoDropped = false;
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
        echoDropped = true;
        memmove(buf, buf + reqLen, rxLen - reqLen);
        rxLen -= reqLen;
        if (rxLen == 0) { lastByte = 0; continue; }
      }
    }
    if (rxLen >= 5 && (buf[1] & 0x80)) expectedLen = 5;  // exception reply
    if (rxLen >= expectedLen) break;
    // End of frame: silence after at least one byte (longer gap at 4800 Bd is still < 20 ms)
    if (rxLen > 0 && lastByte && millis() - lastByte > 20 &&
        (echoChecked || rxLen < reqLen)) break;
    delay(1);
  }
  // A FC 0x06 reply is a byte-for-byte copy of the request. If only one copy
  // arrived, it was the sensor's reply, not a transceiver echo.
  if (echoDropped && rxLen == 0 && expectedLen == reqLen) {
    memcpy(buf, req, reqLen);
    rxLen = reqLen;
    echoDropped = false;
  }
  if (echoDropped && rxLen > 0 && !echoReported) {
    Serial.println("  [info] transceiver echoes transmitted bytes, ignoring the echo");
    echoReported = true;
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
  uint8_t resp[5 + 2 * 16];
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

// Write one register. NEW protocol: FC 0x10 (format from the V2.2 manual).
// OLD protocol: FC 0x06 write single register.
MbResult writeReg(uint8_t addr, uint16_t reg, uint16_t value) {
  uint8_t resp[8];
  size_t rxLen;
  if (proto->writeWithFc10) {
    uint8_t req[11] = {addr, 0x10, (uint8_t)(reg >> 8), (uint8_t)reg, 0x00, 0x01, 0x02,
                       (uint8_t)(value >> 8), (uint8_t)value};
    MbResult r = transact(req, 9, resp, 8, rxLen, RESPONSE_TIMEOUT_MS);
    if (r == MbResult::OK && resp[1] != 0x10) return MbResult::BAD_FRAME;
    return r;
  }
  uint8_t req[8] = {addr, 0x06, (uint8_t)(reg >> 8), (uint8_t)reg,
                    (uint8_t)(value >> 8), (uint8_t)value};
  MbResult r = transact(req, 6, resp, 8, rxLen, RESPONSE_TIMEOUT_MS);
  if (r == MbResult::OK && resp[1] != 0x06) return MbResult::BAD_FRAME;
  return r;
}

// ---------------- Sensor logic ----------------
const char *rangeFlag(bool ok) { return ok ? "" : "  <-- outside spec range"; }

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
  float temperatureC = (int16_t)reg[proto->regTemperature] / 10.0f;  // two's complement
  float moisturePct  = reg[proto->regMoisture] / 10.0f;

  Serial.printf("[read] addr 0x%02X OK in %lu ms (ok %lu / fail %lu)\n", sensorAddr,
                (unsigned long)dt, (unsigned long)okCount, (unsigned long)failCount);
  Serial.printf("  Temperature : %6.1f C%s\n", temperatureC,
                rangeFlag(temperatureC >= -40 && temperatureC <= 80));
  Serial.printf("  Moisture    : %6.1f %%%s\n", moisturePct,
                rangeFlag(moisturePct >= 0 && moisturePct <= 100));
  return true;
}

// Tries the given protocol on its default address, the other common default and broadcast
bool probeProtocol(const Protocol &p) {
  setProtocol(p);
  const uint8_t other = (p.defaultAddr == 0x02) ? 0x01 : 0x02;
  const uint8_t candidates[] = {p.defaultAddr, other, 0x00};
  for (uint8_t a : candidates) {
    uint16_t reg[REG_DATA_COUNT];
    uint8_t replyAddr = 0;
    Serial.printf("[probe] %s, trying 0x%02X ... ", p.name, a);
    MbResult r = readRegsWithWake(a, REG_DATA_START, REG_DATA_COUNT, reg,
                                  RESPONSE_TIMEOUT_MS, &replyAddr);
    if (r == MbResult::OK) {
      Serial.printf("reply from 0x%02X\n", replyAddr);
      if (a == 0x00) {
        Serial.println("[probe] sensor answers broadcast (only valid with ONE sensor on the bus)");
        sensorAddr = replyAddr ? replyAddr : 0x00;
      } else {
        sensorAddr = a;
      }
      Serial.printf("[probe] using %s, address 0x%02X\n", p.name, sensorAddr);
      return true;
    }
    Serial.println(mbResultStr(r));
  }
  return false;
}

bool probe() {
  if (probeProtocol(PROTO_NEW)) return true;
  if (probeProtocol(PROTO_OLD)) return true;
  Serial.println("[probe] no sensor found. Check wiring, power and A/B polarity, or run 'scan'.");
  setProtocol(PROTO_NEW);
  sensorAddr = PROTO_NEW.defaultAddr;
  return false;
}

void scan() {
  Serial.printf("[scan] %s, scanning 1..247, send any key to abort\n", proto->name);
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
  Serial.printf("  protocol     : %s\n", proto->name);
  uint16_t v[2];
  MbResult r = readRegsWithWake(sensorAddr, proto->regAddress, 2, v, RESPONSE_TIMEOUT_MS, nullptr);
  if (r == MbResult::OK) {
    Serial.printf("  0x%04X address: %u\n", proto->regAddress, v[0]);
    Serial.printf("  0x%04X baud   : %u (raw 0x%04X)\n", proto->regBaud, v[1], v[1]);
  } else {
    Serial.printf("  0x%04X..0x%04X not readable: %s\n", proto->regAddress, proto->regBaud, mbResultStr(r));
  }
  if (proto->hasModes) {
    uint16_t mode;
    r = readRegsWithWake(sensorAddr, REG_MODE, 1, &mode, RESPONSE_TIMEOUT_MS, nullptr);
    if (r == MbResult::OK) Serial.printf("  0x0087 mode   : %u\n", mode);
    else Serial.printf("  0x0087 not readable: %s\n", mbResultStr(r));
  }
}

// Passive bus sniffer: prints whatever arrives, grouped into frames by silence.
void listen(uint32_t seconds) {
  bool wasAuto = autoRead;
  autoRead = false;
  Serial.printf("[listen] %lu s at %lu Bd, sending nothing. Any key stops.\n",
                (unsigned long)seconds, (unsigned long)proto->baud);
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
      "  read | auto on|off | interval <ms> | probe | proto new|old | scan\n"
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
  arg.toLowerCase();

  if (cmd == "help") printHelp();
  else if (cmd == "read") readSensor();
  else if (cmd == "probe") probe();
  else if (cmd == "scan") scan();
  else if (cmd == "config") readConfig();
  else if (cmd == "listen") listen(arg.length() ? parseNum(arg) : 10);
  else if (cmd == "auto") { autoRead = (arg == "on"); Serial.printf("auto read %s\n", autoRead ? "on" : "off"); }
  else if (cmd == "debug") { debugFrames = (arg == "on"); Serial.printf("debug %s\n", debugFrames ? "on" : "off"); }
  else if (cmd == "proto") {
    if (arg == "new") setProtocol(PROTO_NEW);
    else if (arg == "old") setProtocol(PROTO_OLD);
    else { Serial.println("proto must be new or old"); return; }
    sensorAddr = proto->defaultAddr;
    Serial.printf("protocol %s, address 0x%02X\n", proto->name, sensorAddr);
  }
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
    MbResult r = writeReg(sensorAddr, proto->regAddress, (uint16_t)a);
    Serial.printf("setaddr 0x%02X -> 0x%02lX: %s\n", sensorAddr, a, mbResultStr(r));
    if (r == MbResult::OK) sensorAddr = a;
  }
  else if (cmd == "mode") {
    if (!proto->hasModes) { Serial.println("working modes exist only on the NEW protocol"); return; }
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
  Serial.println("\n=== Soil temperature + moisture sensor (RS485) test on LaskaKit ESPlan ===");
  Serial.printf("RS485: RX=GPIO%d TX=GPIO%d\n", PIN_RS485_RX, PIN_RS485_TX);

  RS485.begin(PROTO_NEW.baud, SERIAL_8N1, PIN_RS485_RX, PIN_RS485_TX);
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
