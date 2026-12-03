#!/usr/bin/env python3
"""
Simulated Renke RS-FSXCS-N01 stations on pseudo-terminals, for testing the app.

Each station gets a pty whose slave end is symlinked to the given path. The station
only answers when the app has set the line to the station's baud rate (on Linux,
tcgetattr on a pty master returns the slave's settings) and when addressed with its
own address or 0xFF, like the real device.

    sim_stations.py sim/ttyUSB0:9600:3:basic sim/ttyUSB1:none sim/ttyUSB2:4800:1:full

Relative paths are fine; folders are created as needed.
"""
import os
import select
import sys
import termios
import time
import tty

SPEEDS = {getattr(termios, f"B{b}"): b for b in
          (1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200)}
SPEED_CODE = {2400: 0, 4800: 1, 9600: 2, 19200: 3, 38400: 4, 57600: 5, 115200: 6, 1200: 7}


def crc16(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def with_crc(frame):
    c = crc16(frame)
    return frame + bytes([c & 0xFF, c >> 8])


def data_registers(model, t):
    """Registers 500..515. 'basic' = wind + temperature/humidity + pressure only."""
    r = [0] * 16
    r[0] = 23 + int(t) % 5            # wind 2.3..2.7 m/s
    r[1] = 2
    r[2] = 5
    r[3] = 225
    r[4] = 634                          # 63.4 %RH
    r[5] = 0x10000 - 25                 # -2.5 degC
    r[9] = 1002                         # 100.2 kPa
    r[6] = 300                          # noise: 30.0 dB = no sensor
    if model == "full":
        r[6] = 412
        r[7], r[8] = 12, 19
        r[10], r[11] = 0, 18450
        r[13] = 37
        r[14] = 9050
        r[15] = 310
    return r


class Station:
    def __init__(self, path, spec):
        parts = spec.split(":")
        path = os.path.abspath(path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self.silent = parts[0] == "none"
        if not self.silent:
            self.baud, self.addr, self.model = int(parts[0]), int(parts[1]), parts[2]
        self.master, slave = os.openpty()
        tty.setraw(slave)
        self.slave_name = os.ttyname(slave)
        os.close(slave)               # the app opens it by path
        if os.path.lexists(path):
            os.remove(path)
        os.symlink(self.slave_name, path)
        self.buf = bytearray()
        self.last = 0.0

    def line_speed(self):
        try:
            return SPEEDS.get(termios.tcgetattr(self.master)[4])
        except termios.error:
            return None

    def feed(self, data):
        now = time.monotonic()
        if now - self.last > 0.05:     # gap between frames
            self.buf.clear()
        self.last = now
        self.buf += data
        if len(self.buf) < 8:
            return
        frame, self.buf = bytes(self.buf[:8]), bytearray()
        if self.silent or crc16(frame[:6]) != (frame[6] | frame[7] << 8):
            return
        if self.line_speed() != self.baud:
            return                     # wrong baud rate: the real device sees garbage
        addr, fc = frame[0], frame[1]
        if addr not in (self.addr, 0xFF) or fc != 0x03:
            return
        start, count = frame[2] << 8 | frame[3], frame[4] << 8 | frame[5]
        if 500 <= start and start + count <= 516:
            regs = data_registers(self.model, time.time())[start - 500:start - 500 + count]
        elif start == 0x07D0 and count <= 2:
            regs = [self.addr, SPEED_CODE[self.baud]][:count]
        else:
            os.write(self.master, with_crc(bytes([self.addr, 0x83, 0x02])))
            return
        body = bytes([self.addr, 0x03, 2 * count]) + b"".join(
            v.to_bytes(2, "big") for v in regs)
        time.sleep(0.02)
        os.write(self.master, with_crc(body))


def main():
    stations = []
    for arg in sys.argv[1:]:
        path, spec = arg.split(":", 1)
        stations.append(Station(path, spec))
        print(f"{path} -> {stations[-1].slave_name} ({spec})", flush=True)
    by_fd = {s.master: s for s in stations}
    while True:
        ready, _, _ = select.select(list(by_fd), [], [], 0.5)
        for fd in ready:
            try:
                data = os.read(fd, 256)
            except OSError:            # EIO while nobody has the slave open
                time.sleep(0.05)
                continue
            by_fd[fd].feed(data)


if __name__ == "__main__":
    main()
