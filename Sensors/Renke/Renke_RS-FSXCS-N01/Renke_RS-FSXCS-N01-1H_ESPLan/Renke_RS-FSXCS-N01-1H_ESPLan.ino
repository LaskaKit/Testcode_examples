/*
 * Renke RS-FSXCS-N01 weather station test firmware for LaskaKit ESPlan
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
 * Renke RS-FSXCS-N01-* ultrasonic integrated weather station on LaskaKit ESPlan
 *
 * Board:  LaskaKit ESPlan ESP32 LAN8720A RS485 PoE
 *         https://www.laskakit.cz/laskakit-esplan-esp32-lan8720a-max485-poe
 * Sensor: Renke RS-FSXCS-N01-1H / -3H (all variants)
 *         https://www.laskakit.cz/renke-rs-fsxcs-n01-1h-ultrazvukovy-senzor-rychlosti-a-smeru-vetru-teploty--vlhkosti/
 *
 * ESPlan RS485 (hardware auto-direction, no DE pin needed):
 *   RX = GPIO36, TX = GPIO4
 *
 * Sensor wiring to the ESPlan RS485 terminal:
 *   Brown           -> 12/24V IN/OUT   (sensor needs 10 to 30 V DC)
 *   Black           -> GND
 *   Yellow (green)  -> A
 *   Blue            -> B
 *
 * Sensor protocol (Renke user manual V1.8): Modbus-RTU, 4800 8N1, address 0x01.
 *   Registers 500..515 (0x01F4..0x0203), FC 0x03:
 *     500 wind speed        m/s x10          508 PM10 (or CO2)    ug/m3 (ppm)
 *     501 wind force        Beaufort         509 air pressure     kPa x10
 *     502 wind direction    0..7 (0 = N)     510 illuminance      lux, high word
 *     503 wind direction    deg (0 = N)      511 illuminance      lux, low word
 *     504 humidity          %RH x10          512 illuminance      x100 lux
 *     505 temperature       degC x10, signed 513 rainfall         mm x10
 *     506 noise             dB x10           514 compass angle    deg x100 (-CP only)
 *     507 PM2.5 (or CO2)    ug/m3 (ppm)      515 solar radiation  W/m2
 *   Calibration (FC 0x06): 0x6000 wind direction 0 = normal / 1 = rotated 180 deg,
 *     0x6001 write 0xAA = wind speed zero (10 s), 0x6002 write 0x5A = rainfall reset,
 *     0x6003 optical rain sensitivity (default 0x11, lower = more sensitive).
 *   Settings (FC 0x06, Renke common registers): 0x07D0 address,
 *     0x07D1 baud code 0=2400 1=4800 2=9600 3=19200 4=38400 5=57600 6=115200 7=1200.
 *   Sensors the model does not have report 0 or the bottom of their range
 *   (for example noise 30.0 dB).
 *
 * Arduino IDE settings:
 *   Core:           "esp32" by Espressif Systems (Boards Manager), version 2.0.0 or newer
 *   Board:          ESP32 Dev Module
 *   Serial Monitor: 115200 baud, line ending "Newline" or "Both NL & CR"
 *
 * Serial console commands:
 *   help             show commands
 *   read             one measurement now
 *   auto on|off      enable/disable periodic reading
 *   interval <ms>    periodic reading interval
 *   find             try every baud rate with addresses 1, 0xFF and broadcast
 *   use <addr>       talk to this address (decimal or 0x..)
 *   config           read address and baud rate from the sensor
 *   setaddr <addr>   write a new address into the sensor
 *   setbaud <baud>   write a new baud rate into the sensor
 *   flip <0|1>       wind direction normal / rotated by 180 deg
 *   windzero         zero the wind speed (only in still air, takes 10 s)
 *   rainzero         reset the accumulated rainfall
 *   rainsens [val]   read or write the optical rain sensitivity
 *   debug on|off     hex dump of every frame
 */

#include <Arduino.h>

// ---------------- ESPlan hardware ----------------
static constexpr int PIN_RS485_RX = 36;
static constexpr int PIN_RS485_TX = 4;
HardwareSerial &RS485 = Serial1;

// ---------------- Sensor constants ----------------
static constexpr uint32_t DEFAULT_BAUD   = 4800;
static constexpr uint8_t  DEFAULT_ADDR   = 0x01;
static constexpr uint16_t REG_DATA_START = 500;
static constexpr uint8_t  REG_DATA_COUNT = 16;
static constexpr uint16_t REG_ADDRESS    = 0x07D0;
static constexpr uint16_t REG_BAUD       = 0x07D1;
static constexpr uint16_t REG_WIND_FLIP  = 0x6000;
static constexpr uint16_t REG_WIND_ZERO  = 0x6001;
static constexpr uint16_t REG_RAIN_ZERO  = 0x6002;
static constexpr uint16_t REG_RAIN_SENS  = 0x6003;

static const uint32_t BAUD_BY_CODE[] = {2400, 4800, 9600, 19200, 38400, 57600, 115200, 1200};
static const uint32_t FIND_BAUDS[]   = {4800, 9600, 2400, 19200, 38400, 57600, 115200, 1200};

static constexpr uint32_t RESPONSE_TIMEOUT_MS = 500;   // manual: at least 200 ms
static constexpr uint32_t FIND_TIMEOUT_MS     = 300;

// ---------------- Runtime state ----------------
uint8_t  sensorAddr     = DEFAULT_ADDR;
uint32_t sensorBaud     = DEFAULT_BAUD;
bool     autoRead       = true;
bool     debugFrames    = false;
uint32_t readIntervalMs = 2000;
uint32_t lastReadMs     = 0;
uint32_t okCount = 0, failCount = 0;

enum class MbResult { OK, TIMEOUT, CRC_ERROR, EXCEPTION, BAD_FRAME };

struct WeatherData {
  float windSpeed, humidity, temperature, noise, pressureKpa, rainfall, compass;
  uint16_t windForce, windDirLevel, windDirDeg, pm25, pm10, radiation;
  uint32_t lux, lux100;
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

void setBaud(uint32_t baud) {
  RS485.updateBaudRate(baud);
  sensorBaud = baud;
}

// Sends a 6-byte request (CRC appended here) and waits for the whole reply.
// expectedLen is the full normal reply length including CRC.
MbResult transact(uint8_t *req, uint8_t *resp, size_t expectedLen, size_t &rxLen,
                  uint32_t timeoutMs) {
  uint16_t c = crc16(req, 6);
  req[6] = c & 0xFF;   // CRC low byte first
  req[7] = c >> 8;

  while (RS485.available()) RS485.read();  // drop stale bytes
  if (debugFrames) hexDump("TX", req, 8);
  RS485.write(req, 8);
  RS485.flush();                           // wait until the request has left

  // Wait for the reply. One character takes 11 bits; allow 4 characters of silence
  // as end of frame, but never less than 20 ms.
  uint32_t gapMs = 44000UL / sensorBaud + 1;
  if (gapMs < 20) gapMs = 20;
  rxLen = 0;
  uint32_t t0 = millis(), lastByte = 0;
  while (millis() - t0 < timeoutMs + expectedLen * 11000UL / sensorBaud) {
    while (RS485.available() && rxLen < expectedLen) {
      resp[rxLen++] = RS485.read();
      lastByte = millis();
    }
    if (rxLen >= 5 && (resp[1] & 0x80)) expectedLen = 5;  // exception reply
    if (rxLen >= expectedLen) break;
    if (rxLen > 0 && millis() - lastByte > gapMs) break;
    delay(1);
  }

  if (debugFrames && rxLen) hexDump("RX", resp, rxLen);
  if (rxLen == 0) return MbResult::TIMEOUT;
  if (rxLen < 5) return MbResult::BAD_FRAME;
  uint16_t got = resp[rxLen - 2] | (resp[rxLen - 1] << 8);
  if (got != crc16(resp, rxLen - 2)) return MbResult::CRC_ERROR;
  if (resp[1] & 0x80) {
    Serial.printf("  exception code 0x%02X\n", resp[2]);
    return MbResult::EXCEPTION;
  }
  if (rxLen != expectedLen || resp[1] != req[1]) return MbResult::BAD_FRAME;
  return MbResult::OK;
}

// FC 0x03 read holding registers
MbResult readRegs(uint8_t addr, uint16_t start, uint8_t count, uint16_t *out,
                  uint32_t timeoutMs = RESPONSE_TIMEOUT_MS, uint8_t *respAddr = nullptr) {
  uint8_t req[8] = {addr, 0x03, (uint8_t)(start >> 8), (uint8_t)start, 0x00, count};
  uint8_t resp[5 + 2 * REG_DATA_COUNT];
  size_t rxLen;
  MbResult r = transact(req, resp, 5 + 2 * count, rxLen, timeoutMs);
  if (r != MbResult::OK) return r;
  if (resp[2] != 2 * count) return MbResult::BAD_FRAME;
  for (uint8_t i = 0; i < count; i++) out[i] = (resp[3 + 2 * i] << 8) | resp[4 + 2 * i];
  if (respAddr) *respAddr = resp[0];
  return MbResult::OK;
}

// FC 0x06 write a single register; the sensor echoes the request
MbResult writeReg(uint8_t addr, uint16_t reg, uint16_t value) {
  uint8_t req[8] = {addr, 0x06, (uint8_t)(reg >> 8), (uint8_t)reg,
                    (uint8_t)(value >> 8), (uint8_t)value};
  uint8_t resp[8];
  size_t rxLen;
  MbResult r = transact(req, resp, 8, rxLen, RESPONSE_TIMEOUT_MS);
  if (r == MbResult::OK && memcmp(resp + 2, req + 2, 4) != 0) return MbResult::BAD_FRAME;
  return r;
}

// ---------------- Sensor logic ----------------
void decode(const uint16_t *r, WeatherData &d) {
  d.windSpeed    = r[0] / 10.0f;
  d.windForce    = r[1];
  d.windDirLevel = r[2];
  d.windDirDeg   = r[3];
  d.humidity     = r[4] / 10.0f;
  d.temperature  = (int16_t)r[5] / 10.0f;    // two's complement below 0 degC
  d.noise        = r[6] / 10.0f;
  d.pm25         = r[7];
  d.pm10         = r[8];
  d.pressureKpa  = r[9] / 10.0f;
  d.lux          = ((uint32_t)r[10] << 16) | r[11];
  d.lux100       = (uint32_t)r[12] * 100;
  d.rainfall     = r[13] / 10.0f;
  d.compass      = (int16_t)r[14] / 100.0f;
  d.radiation    = r[15];
}

const char *compass8(uint16_t level) {
  static const char *names[] = {"N", "NE", "E", "SE", "S", "SW", "W", "NW"};
  return level < 8 ? names[level] : "?";
}

void printData(const WeatherData &d) {
  Serial.printf("  Wind speed     : %6.1f m/s (%u Bft)\n", d.windSpeed, d.windForce);
  Serial.printf("  Wind direction : %6u deg (%s)\n", d.windDirDeg, compass8(d.windDirLevel));
  Serial.printf("  Temperature    : %6.1f C\n", d.temperature);
  Serial.printf("  Humidity       : %6.1f %%RH\n", d.humidity);
  Serial.printf("  Pressure       : %6.1f kPa\n", d.pressureKpa);
  Serial.println("  -- depending on the model --");
  Serial.printf("  Noise          : %6.1f dB\n", d.noise);
  Serial.printf("  PM2.5 / CO2    : %6u ug/m3 (ppm)\n", d.pm25);
  Serial.printf("  PM10 / CO2     : %6u ug/m3 (ppm)\n", d.pm10);
  Serial.printf("  Illuminance    : %6lu lux\n", (unsigned long)d.lux);
  Serial.printf("  Rainfall       : %6.1f mm\n", d.rainfall);
  Serial.printf("  Solar radiation: %6u W/m2\n", d.radiation);
  Serial.printf("  Compass        : %6.2f deg\n", d.compass);
}

bool readSensor() {
  uint16_t reg[REG_DATA_COUNT];
  MbResult r = readRegs(sensorAddr, REG_DATA_START, REG_DATA_COUNT, reg);
  if (r != MbResult::OK) {
    failCount++;
    Serial.printf("[read] addr 0x%02X: %s (ok %lu / fail %lu)\n", sensorAddr, mbResultStr(r),
                  (unsigned long)okCount, (unsigned long)failCount);
    return false;
  }
  okCount++;
  WeatherData d;
  decode(reg, d);
  Serial.printf("[read] addr 0x%02X OK (ok %lu / fail %lu)\n", sensorAddr,
                (unsigned long)okCount, (unsigned long)failCount);
  printData(d);
  return true;
}

void readConfig() {
  uint16_t v[2];
  MbResult r = readRegs(sensorAddr, REG_ADDRESS, 2, v);
  if (r != MbResult::OK) {
    Serial.printf("[config] not readable: %s\n", mbResultStr(r));
    return;
  }
  uint32_t baud = v[1] < 8 ? BAUD_BY_CODE[v[1]] : 0;
  Serial.printf("[config] address %u, baud code %u = %lu%s\n", v[0], v[1], (unsigned long)baud,
                baud == sensorBaud ? "" : "  (does not match the rate in use!)");
}

// Same idea as the vendor tool's "test baud rate": every baud rate, a few addresses
bool findSensor() {
  const uint8_t addrs[] = {sensorAddr, 0x01, 0xFF, 0x00};
  for (uint32_t baud : FIND_BAUDS) {
    setBaud(baud);
    Serial.printf("[find] %lu baud\n", (unsigned long)baud);
    for (uint8_t a : addrs) {
      uint16_t reg;
      uint8_t replyAddr = 0;
      if (readRegs(a, REG_DATA_START, 1, &reg, FIND_TIMEOUT_MS, &replyAddr) == MbResult::OK) {
        if (replyAddr >= 1 && replyAddr <= 254) sensorAddr = replyAddr;
        Serial.printf("[find] sensor found: address 0x%02X, %lu baud\n", sensorAddr,
                      (unsigned long)baud);
        return true;
      }
    }
  }
  setBaud(DEFAULT_BAUD);
  Serial.println("[find] no sensor found. Check 10-30 V power, GND and A/B polarity.");
  return false;
}

// ---------------- Console ----------------
long parseNum(const String &s) { return strtol(s.c_str(), nullptr, 0); }  // dec or 0x..

void printHelp() {
  Serial.println(
      "Commands:\n"
      "  read | auto on|off | interval <ms> | find | use <addr> | config\n"
      "  setaddr <addr> | setbaud <baud> | flip <0|1> | windzero | rainzero\n"
      "  rainsens [value] | debug on|off | help");
}

void reportWrite(const char *what, MbResult r) {
  Serial.printf("[%s] %s\n", what, mbResultStr(r));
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
  else if (cmd == "find") { if (findSensor()) readConfig(); }
  else if (cmd == "config") readConfig();
  else if (cmd == "auto") { autoRead = (arg == "on"); Serial.printf("auto read %s\n", autoRead ? "on" : "off"); }
  else if (cmd == "debug") { debugFrames = (arg == "on"); Serial.printf("debug %s\n", debugFrames ? "on" : "off"); }
  else if (cmd == "interval") {
    long ms = parseNum(arg);
    if (ms >= 500) { readIntervalMs = ms; Serial.printf("interval %ld ms\n", ms); }
    else Serial.println("interval must be >= 500 ms");
  }
  else if (cmd == "use") {
    long a = parseNum(arg);
    if (a >= 1 && a <= 254) { sensorAddr = a; Serial.printf("using address 0x%02X\n", sensorAddr); }
    else Serial.println("address must be 1..254");
  }
  else if (cmd == "setaddr") {
    long a = parseNum(arg);
    if (a < 1 || a > 254) { Serial.println("address must be 1..254"); return; }
    MbResult r = writeReg(sensorAddr, REG_ADDRESS, (uint16_t)a);
    reportWrite("setaddr", r);
    if (r == MbResult::OK) { sensorAddr = a; delay(300); readConfig(); }
  }
  else if (cmd == "setbaud") {
    long baud = parseNum(arg);
    int code = -1;
    for (int i = 0; i < 8; i++) if (BAUD_BY_CODE[i] == (uint32_t)baud) code = i;
    if (code < 0) { Serial.println("baud must be 1200, 2400, 4800, 9600, 19200, 38400, 57600 or 115200"); return; }
    MbResult r = writeReg(sensorAddr, REG_BAUD, (uint16_t)code);
    reportWrite("setbaud", r);
    if (r == MbResult::OK) {
      setBaud(baud);
      delay(500);
      readConfig();
      Serial.println("If the sensor stopped answering, power cycle it and use 'find'.");
    }
  }
  else if (cmd == "flip") {
    long v = parseNum(arg);
    if (v != 0 && v != 1) { Serial.println("flip 0 = normal, flip 1 = rotated by 180 deg"); return; }
    reportWrite("flip", writeReg(sensorAddr, REG_WIND_FLIP, v));
  }
  else if (cmd == "windzero") {
    MbResult r = writeReg(sensorAddr, REG_WIND_ZERO, 0xAA);
    reportWrite("windzero", r);
    if (r == MbResult::OK) { Serial.println("wait 10 s..."); delay(10000); lastReadMs = millis(); }
  }
  else if (cmd == "rainzero") reportWrite("rainzero", writeReg(sensorAddr, REG_RAIN_ZERO, 0x5A));
  else if (cmd == "rainsens") {
    if (arg.length()) {
      long v = parseNum(arg);
      if (v < 1 || v > 255) { Serial.println("value must be 1..255 (default 0x11)"); return; }
      reportWrite("rainsens", writeReg(sensorAddr, REG_RAIN_SENS, v));
    } else {
      uint16_t v;
      MbResult r = readRegs(sensorAddr, REG_RAIN_SENS, 1, &v);
      if (r == MbResult::OK) Serial.printf("[rainsens] 0x%02X\n", v);
      else reportWrite("rainsens", r);
    }
  }
  else Serial.println("unknown command, type 'help'");
}

// ---------------- Arduino entry points ----------------
void setup() {
  Serial.begin(115200);
  delay(300);
  Serial.println("\n=== Renke RS-FSXCS-N01 on LaskaKit ESPlan ===");
  Serial.printf("RS485: RX=GPIO%d TX=GPIO%d, %lu 8N1, address 0x%02X\n", PIN_RS485_RX,
                PIN_RS485_TX, (unsigned long)DEFAULT_BAUD, DEFAULT_ADDR);

  RS485.begin(DEFAULT_BAUD, SERIAL_8N1, PIN_RS485_RX, PIN_RS485_TX);
  delay(1000);  // let the sensor boot

  if (readSensor()) readConfig();
  else Serial.println("No reply with the factory settings, type 'find' to search.");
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
