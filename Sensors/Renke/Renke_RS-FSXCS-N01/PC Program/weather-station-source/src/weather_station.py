#!/usr/bin/env python3
# RS-FSXCS-N01 Weather Station Tool
# Copyright (C) 2026  LaskaKit s.r.o.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""
RS-FSXCS-N01 Weather Station Tool

Reads and configures the Renke RS-FSXCS-N01 ultrasonic integrated weather station
over a USB to RS485 adapter (CH340, CP2102, FT232 and similar) using Modbus-RTU.
An open replacement for the vendor's "485 Parameter Configuration Tool".
Runs on Linux, macOS and Windows.

Requirements: Python 3.9+ and PySide6   (pip install PySide6)
Run:          python3 weather_station.py
"""

import csv
import datetime
import os
import re
import sys

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPlainTextEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

APP_NAME = "RS-FSXCS-N01 Weather Station Tool"
APP_VERSION = "1.1.0"
APP_COPYRIGHT = "Copyright (C) 2026 LaskaKit s.r.o."


def resource_path(name):
    """Locate bundled files both when frozen by PyInstaller and when run from source."""
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "packaging")
    return os.path.join(base, name)


# ---------------------------------------------------------------- sensor constants
# Source: Renke RS-FSXCS-N01-* user manual V1.8, chapter 5 (registers 500..515, 0x6000..0x6003)
# and Renke's common settings registers 0x07D0 (address) / 0x07D1 (baud rate code).
DEFAULT_ADDRESS = 0x01
DEFAULT_BAUD = 4800
DATA_START, DATA_COUNT = 500, 16          # 0x01F4 .. 0x0203
REG_ADDRESS, REG_BAUD = 0x07D0, 0x07D1
REG_WIND_DIR_FLIP = 0x6000                # 0 = normal, 1 = rotated by 180°
REG_WIND_ZERO = 0x6001                    # write 0xAA, device zeroes within 10 s
REG_RAIN_ZERO = 0x6002                    # write 0x5A
REG_RAIN_SENS = 0x6003                    # optical rain sensitivity, default 0x11
WIND_ZERO_MAGIC, RAIN_ZERO_MAGIC, RAIN_SENS_DEFAULT = 0xAA, 0x5A, 0x11

BAUD_RATES = [1200, 2400, 4800, 9600, 19200, 38400, 57600, 115200]
BAUD_CODES = {0: 2400, 1: 4800, 2: 9600, 3: 19200, 4: 38400, 5: 57600, 6: 115200, 7: 1200}
CODE_FOR_BAUD = {b: c for c, b in BAUD_CODES.items()}
# order used by "Find sensor": factory default first, then the common ones
SCAN_BAUDS = [4800, 9600, 2400, 19200, 38400, 57600, 115200, 1200]
SCAN_ADDRESSES = [0x01, 0xFF, 0x00]

RESPONSE_TIMEOUT_MS = 500       # manual: wait at least 200 ms
SCAN_TIMEOUT_MS = 300
KNOWN_USB_RS485_VIDS = {0x1A86, 0x10C4, 0x0403, 0x067B}  # WCH, Silabs, FTDI, Prolific

COMPASS_8 = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
COMPASS_16 = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
              "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]

# key, label, unit, tooltip.  Display order.
FIELDS = [
    ("wind_speed", "Wind speed", "m/s", "Register 500, value / 10"),
    ("wind_level", "Wind force", "Bft", "Register 501, Beaufort level for the current wind speed"),
    ("wind_dir", "Wind direction", "", "Register 503 (degrees, 0 = north, clockwise) "
                                       "and 502 (8-point level)"),
    ("temperature", "Temperature", "°C", "Register 505, signed value / 10"),
    ("humidity", "Humidity", "%RH", "Register 504, value / 10"),
    ("pressure", "Pressure", "hPa", "Register 509, kPa / 10, shown in hPa"),
    ("noise", "Noise", "dB", "Register 506, value / 10. Reads 30 dB when no noise sensor is fitted."),
    ("pm25", "PM2.5 / CO2", "", "Register 507: PM2.5 in µg/m³, or CO2 in ppm on CO2 variants"),
    ("pm10", "PM10 / CO2", "", "Register 508: PM10 in µg/m³, or CO2 in ppm on CO2 variants"),
    ("lux", "Illuminance", "lx", "Registers 510 (high word) and 511 (low word)"),
    ("rain", "Rainfall", "mm", "Register 513, value / 10"),
    ("radiation", "Solar radiation", "W/m²", "Register 515"),
    ("compass", "Compass", "°", "Register 514, value / 100 (only with built-in compass, -CP)"),
]
# Sensor detection.
# The station has no register that says which sensors are fitted: a sensor the model
# lacks keeps reporting an idle value (0, or 30.0 dB for noise). A card is greyed out
# while every reading since connecting has had its idle value, and returns to normal
# the first time a real value arrives. Wind is never greyed out, every variant has it.
# key -> (test that is True when the reading looks idle, explanation for the tooltip)
NOT_DETECTED_TIP = "Greyed out: every reading since connecting was {idle}, which is what " \
                   "the station reports when this sensor is not fitted."
OPTIONAL_SENSORS = {
    "temperature": (lambda v: v["temperature"] == 0 and v["humidity"] == 0,
                    NOT_DETECTED_TIP.format(idle="0 °C together with 0 %RH")),
    "humidity": (lambda v: v["humidity"] == 0, NOT_DETECTED_TIP.format(idle="0 %RH")),
    "pressure": (lambda v: v["pressure_kpa"] == 0, NOT_DETECTED_TIP.format(idle="0 hPa")),
    "noise": (lambda v: v["noise"] in (0, 30.0),
              NOT_DETECTED_TIP.format(idle="30.0 dB (the bottom of the range)")),
    "pm25": (lambda v: v["pm25"] == 0, NOT_DETECTED_TIP.format(idle="0")),
    "pm10": (lambda v: v["pm10"] == 0, NOT_DETECTED_TIP.format(idle="0")),
    "lux": (lambda v: v["lux"] == 0 and v["lux_x100"] == 0,
            NOT_DETECTED_TIP.format(idle="0 lx") + " A fitted sensor also reads 0 in "
            "complete darkness, so this turns normal once there is light."),
    "rain": (lambda v: v["rain"] == 0,
             NOT_DETECTED_TIP.format(idle="0 mm") + " A fitted rain sensor also reads 0 "
             "until it rains (or after the rainfall reset), so this turns normal with the "
             "first rain."),
    "radiation": (lambda v: v["radiation"] == 0,
                  NOT_DETECTED_TIP.format(idle="0 W/m²") + " A fitted sensor also reads 0 "
                  "at night, so this turns normal in daylight."),
    "compass": (lambda v: v["compass"] == 0, NOT_DETECTED_TIP.format(idle="0.00°")),
}

CSV_COLUMNS = ["wind_speed", "wind_level", "wind_dir_level", "wind_dir", "humidity",
               "temperature", "noise", "pm25", "pm10", "pressure_kpa", "lux", "lux_x100",
               "rain", "compass", "radiation"]


def port_display_name(info: QSerialPortInfo) -> str:
    """COM3 on Windows, /dev/ttyUSB0 or /dev/cu.usbserial-1410 elsewhere."""
    return info.portName() if sys.platform == "win32" else info.systemLocation()


def natural_key(text):
    """Sort ttyUSB2 before ttyUSB10 and COM3 before COM10."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", text)]


def list_serial_ports():
    """Available ports in natural order. On macOS every device appears twice, as
    /dev/cu.* and /dev/tty.*; only the cu.* entry is kept (the one meant for outgoing use)."""
    ports = QSerialPortInfo.availablePorts()
    if sys.platform == "darwin":
        names = {p.portName() for p in ports}
        ports = [p for p in ports
                 if not (p.portName().startswith("tty.") and "cu." + p.portName()[4:] in names)]
    return sorted(ports, key=lambda p: natural_key(port_display_name(p)))


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def with_crc(frame: bytes) -> bytes:
    c = crc16(frame)
    return frame + bytes([c & 0xFF, c >> 8])


def s16(v):
    return v - 0x10000 if v >= 0x8000 else v


def decode_registers(regs):
    """regs[0] is register 500."""
    r = regs
    return {
        "wind_speed": r[0] / 10,
        "wind_level": r[1],
        "wind_dir_level": r[2],
        "wind_dir": r[3],
        "humidity": r[4] / 10,
        "temperature": s16(r[5]) / 10,
        "noise": r[6] / 10,
        "pm25": r[7],
        "pm10": r[8],
        "pressure_kpa": r[9] / 10,
        "lux": (r[10] << 16) | r[11],
        "lux_x100": r[12] * 100,
        "rain": r[13] / 10,
        "compass": s16(r[14]) / 100,
        "radiation": r[15],
    }


def format_values(v):
    """Text for each display card."""
    level = v["wind_dir_level"]
    level_txt = COMPASS_8[level] if 0 <= level < 8 else f"level {level}"
    deg = v["wind_dir"]
    return {
        "wind_speed": f"{v['wind_speed']:.1f}",
        "wind_level": str(v["wind_level"]),
        "wind_dir": f"{deg}° {COMPASS_16[round(deg / 22.5) % 16]}" if deg <= 360
                    else level_txt,
        "temperature": f"{v['temperature']:.1f}",
        "humidity": f"{v['humidity']:.1f}",
        "pressure": f"{v['pressure_kpa'] * 10:.0f}",
        "noise": f"{v['noise']:.1f}",
        "pm25": str(v["pm25"]),
        "pm10": str(v["pm10"]),
        "lux": f"{v['lux']:,}".replace(",", " "),
        "rain": f"{v['rain']:.1f}",
        "radiation": str(v["radiation"]),
        "compass": f"{v['compass']:.2f}",
    }


# ---------------------------------------------------------------- Modbus over QSerialPort
class ModbusLink(QObject):
    """Asynchronous, one-request-at-a-time Modbus-RTU master (functions 0x03 and 0x06)."""

    finished = Signal(object, int, object, str)   # job, reply address, payload|None, error
    traffic = Signal(str, bytes)                  # "TX"/"RX", raw bytes

    def __init__(self, port: QSerialPort):
        super().__init__()
        self.port = port
        self.port.readyRead.connect(self._on_ready_read)
        self.timeout_timer = QTimer(self, singleShot=True)
        self.timeout_timer.timeout.connect(self._on_frame_done)
        self.gap_timer = QTimer(self, singleShot=True)
        self.gap_timer.timeout.connect(self._on_frame_done)
        self.busy = False
        self._buf = bytearray()
        self._job = None

    def _char_ms(self):
        return 11000 / max(self.port.baudRate(), 1)     # 1 start + 8 data + 1 stop, rounded up

    def read(self, address, start, count, job, timeout_ms=RESPONSE_TIMEOUT_MS):
        frame = bytes([address, 0x03, start >> 8, start & 0xFF, count >> 8, count & 0xFF])
        return self._start(frame, 5 + 2 * count, dict(job, fc=0x03, count=count), timeout_ms)

    def write(self, address, register, value, job, timeout_ms=RESPONSE_TIMEOUT_MS):
        frame = bytes([address, 0x06, register >> 8, register & 0xFF, value >> 8, value & 0xFF])
        return self._start(frame, 8, dict(job, fc=0x06, register=register, value=value),
                           timeout_ms)

    def _start(self, frame, expected, job, timeout_ms):
        if self.busy or not self.port.isOpen():
            return False
        self.busy = True
        self._job, self._expected = job, expected
        frame = with_crc(frame)
        self.port.readAll()  # discard stale bytes
        self._buf.clear()
        self.traffic.emit("TX", frame)
        self.port.write(frame)
        # allow for the time the request and the reply spend on the wire at low baud rates
        self.timeout_timer.start(int(timeout_ms + (len(frame) + expected) * self._char_ms()))
        return True

    def _on_ready_read(self):
        if not self.busy:
            self.port.readAll()
            return
        self._buf += bytes(self.port.readAll())
        expected = self._expected
        if len(self._buf) >= 2 and self._buf[1] & 0x80:
            expected = 5
        if len(self._buf) >= expected:
            self._on_frame_done()
        else:
            self.gap_timer.start(max(30, int(40 * self._char_ms())))

    def _on_frame_done(self):
        if not self.busy:
            return
        self.timeout_timer.stop()
        self.gap_timer.stop()
        buf = bytes(self._buf)
        if buf:
            self.traffic.emit("RX", buf)
        job = self._job
        if not buf:
            return self._finish(None, "timeout, no reply")
        if len(buf) < 5:
            return self._finish(None, "frame too short")
        if crc16(buf[:-2]) != (buf[-2] | buf[-1] << 8):
            return self._finish(None, "CRC error")
        if buf[1] & 0x80:
            return self._finish(None, f"Modbus exception 0x{buf[2]:02X}", buf[0])
        if buf[1] != job["fc"]:
            return self._finish(None, "unexpected function code in reply", buf[0])
        if job["fc"] == 0x03:
            n = job["count"]
            if buf[2] != 2 * n or len(buf) != 5 + 2 * n:
                return self._finish(None, "unexpected reply length", buf[0])
            regs = [(buf[3 + 2 * i] << 8) | buf[4 + 2 * i] for i in range(n)]
            return self._finish(regs, "", buf[0])
        # 0x06: the reply echoes register and value
        if len(buf) != 8 or ((buf[2] << 8) | buf[3]) != job["register"] \
                or ((buf[4] << 8) | buf[5]) != job["value"]:
            return self._finish(None, "write not confirmed", buf[0])
        return self._finish(job["value"], "", buf[0])

    def _finish(self, payload, err, reply_address=None):
        self.busy = False
        job = self._job
        addr = reply_address if reply_address is not None else job.get("address", 0)
        self.finished.emit(job, addr, payload, err)

    def abort(self):
        self.timeout_timer.stop()
        self.gap_timer.stop()
        self.busy = False


# ---------------------------------------------------------------- UI pieces
class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"About {APP_NAME}")
        lay = QVBoxLayout(self)
        lay.setSpacing(12)

        logo_file = resource_path("laskakit-logo.png")
        if os.path.exists(logo_file):
            logo = QLabel()
            pix = QPixmap(logo_file)
            dpr = self.devicePixelRatioF()
            pix = pix.scaledToWidth(int(380 * dpr), Qt.SmoothTransformation)
            pix.setDevicePixelRatio(dpr)
            logo.setPixmap(pix)
            logo.setAlignment(Qt.AlignCenter)
            lay.addWidget(logo)

        text = QLabel(
            f"<h3 style='margin-bottom:0'>{APP_NAME} {APP_VERSION}</h3>"
            "<p><b>Designed by LaskaKit s.r.o.</b><br>"
            "<a href='https://www.laskakit.cz'>www.laskakit.cz</a></p>"
            "<p>Reads and configures the Renke RS-FSXCS-N01 ultrasonic weather station "
            "over a USB to RS485 adapter (Modbus-RTU). Not affiliated with Shandong Renke.</p>"
            f"<p>{APP_COPYRIGHT}<br>"
            "This program is free software: you can redistribute it and/or modify it under "
            "the terms of the GNU General Public License version 3 or later. It comes with "
            "ABSOLUTELY NO WARRANTY. "
            "<a href='https://www.gnu.org/licenses/gpl-3.0.html'>GNU GPL v3</a></p>"
            "<p style='font-size:small'>The LaskaKit name and logo are trademarks of "
            "LaskaKit s.r.o. and are not covered by the GPL.</p>")
        text.setWordWrap(True)
        text.setOpenExternalLinks(True)
        text.setTextFormat(Qt.RichText)
        text.setMinimumWidth(380)
        lay.addWidget(text)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.setFixedWidth(self.sizeHint().width())


class ValueCard(QFrame):
    def __init__(self, label, unit, tooltip):
        super().__init__()
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumWidth(170)
        self.base_tip = tooltip
        self.setToolTip(tooltip)
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.title = QLabel(label)
        top.addWidget(self.title)
        top.addStretch()
        self.status = QLabel("not detected")
        sf = QFont()
        sf.setItalic(True)
        self.status.setFont(sf)
        self.status.setEnabled(False)          # drawn in the palette's disabled (grey) colour
        self.status.hide()
        top.addWidget(self.status)
        lay.addLayout(top)
        self.value = QLabel("--")
        f = QFont()
        f.setPointSize(20)
        f.setBold(True)
        self.value.setFont(f)
        self.unit = unit
        lay.addWidget(self.value)

    def set_value(self, text):
        self.value.setText(f"{text} {self.unit}".strip())

    def set_detected(self, detected, why=""):
        """Grey the card out (detected=False) when the sensor looks absent."""
        self.title.setEnabled(detected)
        self.value.setEnabled(detected)
        self.status.setVisible(not detected)
        self.setToolTip(self.base_tip if detected else f"{self.base_tip}\n\n{why}")

    def reset(self):
        self.value.setText("--")
        self.set_detected(True)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.port = QSerialPort(self)
        self.port.errorOccurred.connect(self._on_port_error)
        self.link = ModbusLink(self.port)
        self.link.finished.connect(self._on_result)
        self.link.traffic.connect(self._on_traffic)
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self._poll)
        self.scan_queue = []          # (baud, address) still to try on the current port
        self.scan_ports = []          # ports still to search
        self.scan_location = None     # port being searched
        self.scan_bauds = self.scan_addresses = []
        self.scanning = False
        # stations found by the last search: location -> {"number", "baud", "address"},
        # in the order they were found
        self.found_stations = {}
        self.seen_real = set()        # optional sensors that have reported a real value
        self.ok_count_since_connect = 0
        self.baud_verified = False
        self.csv_file = None
        self.csv_writer = None
        self.ok_count = self.fail_count = 0
        self._build_ui()
        self.refresh_ports()

    # ---------- layout
    def _build_ui(self):
        central = QWidget()
        root = QVBoxLayout(central)

        conn = QGroupBox("Connection")
        cl = QHBoxLayout(conn)
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(260)
        self.port_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.port_combo.currentIndexChanged.connect(self._on_port_selected)
        refresh = self.refresh_btn = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_ports)
        self.baud_combo = QComboBox()
        for b in BAUD_RATES:
            self.baud_combo.addItem(str(b), b)
        self.baud_combo.setCurrentText(str(DEFAULT_BAUD))
        self.addr_spin = QSpinBox()
        self.addr_spin.setRange(1, 254)
        self.addr_spin.setValue(DEFAULT_ADDRESS)
        self.addr_spin.setDisplayIntegerBase(10)
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self.toggle_connection)
        self.scan_btn = QPushButton("Find sensor")
        self.scan_btn.setToolTip("Searches every USB serial port (and the selected port) at every\n"
                                 "baud rate with addresses 1, 0xFF and broadcast, then connects\n"
                                 "to the first weather station found.\n"
                                 "Connect only one station to each RS485 adapter while searching.")
        self.scan_btn.clicked.connect(self.start_scan)
        for w in (QLabel("Port"), self.port_combo, refresh, QLabel("Baud"), self.baud_combo,
                  QLabel("Address"), self.addr_spin, self.connect_btn, self.scan_btn):
            cl.addWidget(w)
        cl.addStretch()
        root.addWidget(conn)

        tabs = QTabWidget()
        tabs.addTab(self._build_data_tab(), "Measurements")
        tabs.addTab(self._build_settings_tab(), "Settings and calibration")
        root.addWidget(tabs)

        log_box = QGroupBox("Log")
        ll = QVBoxLayout(log_box)
        self.hex_check = QCheckBox("Show raw Modbus frames")
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMaximumBlockCount(2000)
        self.log.setFont(QFont("monospace"))
        ll.addWidget(self.hex_check)
        ll.addWidget(self.log)
        root.addWidget(log_box, 1)

        self.setCentralWidget(central)
        self._set_connected(False)
        self.resize(980, 760)

    def _build_data_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        ctl = QHBoxLayout()
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 3600)
        self.interval_spin.setValue(2)
        self.interval_spin.setSuffix(" s")
        self.interval_spin.valueChanged.connect(
            lambda v: self.poll_timer.setInterval(v * 1000))
        self.poll_btn = QPushButton("Start polling")
        self.poll_btn.setCheckable(True)
        self.poll_btn.toggled.connect(self.toggle_polling)
        self.read_btn = QPushButton("Read once")
        self.read_btn.clicked.connect(lambda: self._read_data("read"))
        self.csv_btn = QPushButton("Log to CSV...")
        self.csv_btn.setCheckable(True)
        self.csv_btn.toggled.connect(self.toggle_csv)
        for w in (QLabel("Interval"), self.interval_spin, self.poll_btn, self.read_btn,
                  self.csv_btn):
            ctl.addWidget(w)
        ctl.addStretch()
        about_btn = QPushButton("About")
        about_btn.clicked.connect(self.show_about)
        ctl.addWidget(about_btn)
        lay.addLayout(ctl)

        grid = QGridLayout()
        self.cards = {}
        for i, (key, label, unit, tip) in enumerate(FIELDS):
            card = ValueCard(label, unit, tip)
            self.cards[key] = card
            grid.addWidget(card, i // 5, i % 5)
        lay.addLayout(grid)
        note = QLabel("Sensors your model does not have keep reporting 0 (noise: 30 dB), so "
                      "they are greyed out as \"not detected\". Light, rain and radiation "
                      "also read 0 in darkness or dry weather and turn normal once they "
                      "measure something. Hover a card for details.")
        note.setStyleSheet("color: palette(mid);")
        note.setWordWrap(True)
        lay.addWidget(note)
        return page

    def _build_settings_tab(self):
        page = QWidget()
        lay = QVBoxLayout(page)

        comm = QGroupBox("Communication (connect only one sensor to the bus)")
        g = QGridLayout(comm)
        self.read_cfg_btn = QPushButton("Read current settings")
        self.read_cfg_btn.clicked.connect(lambda: self.read_settings())
        self.cfg_label = QLabel("Address: --   Baud rate: --")
        g.addWidget(self.read_cfg_btn, 0, 0)
        g.addWidget(self.cfg_label, 0, 1, 1, 3)

        self.new_addr_spin = QSpinBox()
        self.new_addr_spin.setRange(1, 254)
        self.new_addr_spin.setValue(DEFAULT_ADDRESS)
        self.write_addr_btn = QPushButton("Write address")
        self.write_addr_btn.clicked.connect(self.write_address)
        g.addWidget(QLabel("New address"), 1, 0)
        g.addWidget(self.new_addr_spin, 1, 1)
        g.addWidget(self.write_addr_btn, 1, 2)

        self.new_baud_combo = QComboBox()
        for b in BAUD_RATES:
            self.new_baud_combo.addItem(str(b), b)
        self.new_baud_combo.setCurrentText(str(DEFAULT_BAUD))
        self.write_baud_btn = QPushButton("Write baud rate")
        self.write_baud_btn.setToolTip("Enabled after 'Read current settings' confirms the "
                                       "baud rate coding of this sensor.")
        self.write_baud_btn.clicked.connect(self.write_baud)
        g.addWidget(QLabel("New baud rate"), 2, 0)
        g.addWidget(self.new_baud_combo, 2, 1)
        g.addWidget(self.write_baud_btn, 2, 2)
        g.setColumnStretch(3, 1)
        lay.addWidget(comm)

        cal = QGroupBox("Calibration")
        c = QGridLayout(cal)
        self.flip_combo = QComboBox()
        self.flip_combo.addItem("Normal (0)", 0)
        self.flip_combo.addItem("Rotated by 180° (1)", 1)
        self.flip_btn = QPushButton("Write")
        self.flip_btn.clicked.connect(self.write_flip)
        c.addWidget(QLabel("Wind direction"), 0, 0)
        c.addWidget(self.flip_combo, 0, 1)
        c.addWidget(self.flip_btn, 0, 2)

        self.wind_zero_btn = QPushButton("Zero wind speed...")
        self.wind_zero_btn.setToolTip("Only in still air (cover the sensor). Takes about 10 s.")
        self.wind_zero_btn.clicked.connect(self.zero_wind)
        self.rain_zero_btn = QPushButton("Reset rainfall to 0")
        self.rain_zero_btn.clicked.connect(self.zero_rain)
        c.addWidget(self.wind_zero_btn, 1, 0)
        c.addWidget(self.rain_zero_btn, 1, 1)

        self.sens_spin = QSpinBox()
        self.sens_spin.setRange(1, 255)
        self.sens_spin.setDisplayIntegerBase(16)
        self.sens_spin.setPrefix("0x")
        self.sens_spin.setValue(RAIN_SENS_DEFAULT)
        self.sens_spin.setToolTip("Default 0x11. A lower value makes the optical rain "
                                  "sensor more sensitive.")
        self.sens_read_btn = QPushButton("Read")
        self.sens_read_btn.clicked.connect(self.read_sensitivity)
        self.sens_btn = QPushButton("Write")
        self.sens_btn.clicked.connect(self.write_sensitivity)
        c.addWidget(QLabel("Optical rain sensitivity"), 2, 0)
        c.addWidget(self.sens_spin, 2, 1)
        c.addWidget(self.sens_btn, 2, 2)
        c.addWidget(self.sens_read_btn, 2, 3)
        c.setColumnStretch(4, 1)
        lay.addWidget(cal)
        lay.addStretch()
        return page

    # ---------- helpers
    def log_msg(self, text):
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.log.appendPlainText(f"{ts}  {text}")

    def _set_connected(self, on):
        self.connect_btn.setText("Disconnect" if on else "Connect")
        for w in (self.poll_btn, self.read_btn, self.read_cfg_btn, self.write_addr_btn,
                  self.flip_btn, self.wind_zero_btn, self.rain_zero_btn, self.sens_btn,
                  self.sens_read_btn):
            w.setEnabled(on)
        self.write_baud_btn.setEnabled(on and self.baud_verified)
        self.baud_combo.setEnabled(not on)
        self.port_combo.setEnabled(not on)
        if not on and self.poll_btn.isChecked():
            self.poll_btn.setChecked(False)

    def _update_status(self, extra=""):
        self.statusBar().showMessage(
            f"OK {self.ok_count}   Failed {self.fail_count}   {extra}")

    def _addr(self):
        return self.addr_spin.value()

    def _busy_warning(self):
        self.log_msg("Busy, previous request still running")

    # ---------- ports
    def refresh_ports(self):
        """Fill the port list. Weather stations found by the last search come first,
        labelled "<port> - Weather Station N"; the other ports follow in natural order."""
        previous = self.port_combo.currentData()
        self.port_combo.blockSignals(True)
        self.port_combo.clear()
        infos = {info.systemLocation(): info for info in list_serial_ports()}
        for location, station in self.found_stations.items():
            info = infos.get(location)
            if info is None:
                continue                            # adapter unplugged since the search
            self.port_combo.addItem(
                f"{port_display_name(info)} - Weather Station {station['number']}", location)
        preferred = -1
        for location, info in infos.items():
            if location in self.found_stations:
                continue
            desc = info.description() or info.manufacturer() or "serial port"
            self.port_combo.addItem(f"{port_display_name(info)}  ({desc})", location)
            if info.hasVendorIdentifier() and info.vendorIdentifier() in KNOWN_USB_RS485_VIDS \
                    and preferred < 0:
                preferred = self.port_combo.count() - 1
        if self.port_combo.count() == 0:
            self.port_combo.addItem("No serial ports found", None)
        keep = self.port_combo.findData(previous) if previous else -1
        if keep >= 0:
            self.port_combo.setCurrentIndex(keep)
        elif any(loc in infos for loc in self.found_stations):
            self.port_combo.setCurrentIndex(0)
        elif preferred >= 0:
            self.port_combo.setCurrentIndex(preferred)
        self.port_combo.blockSignals(False)
        self._on_port_selected()

    def _port_label(self, location):
        for info in list_serial_ports():
            if info.systemLocation() == location:
                return port_display_name(info)
        return location

    def _on_port_selected(self, *_):
        """Choosing a found station also selects the baud rate and address it answered on."""
        station = self.found_stations.get(self.port_combo.currentData())
        if station and not self.port.isOpen() and not self.scanning:
            self.baud_combo.setCurrentText(str(station["baud"]))
            self.addr_spin.setValue(station["address"])

    def _select_port(self, location):
        i = self.port_combo.findData(location)
        if i >= 0:
            self.port_combo.setCurrentIndex(i)
        self._on_port_selected()

    def _open_port(self, baud, location=None, quiet=False):
        location = location or self.port_combo.currentData()
        if not location:
            if not quiet:
                QMessageBox.warning(self, "No port",
                                    "Plug in the USB RS485 adapter and press Refresh.")
            return False
        self.port.setPortName(location)
        self.port.setBaudRate(baud)
        self.port.setDataBits(QSerialPort.Data8)
        self.port.setParity(QSerialPort.NoParity)
        self.port.setStopBits(QSerialPort.OneStop)
        self.port.setFlowControl(QSerialPort.NoFlowControl)
        if not self.port.open(QSerialPort.ReadWrite):
            hint = ""
            if sys.platform.startswith("linux"):
                hint = ("\n\nOn Linux, make sure your user is in the 'dialout' group:\n"
                        "sudo usermod -aG dialout $USER   (then log out and back in)")
            if quiet:
                self.log_msg(f"  Cannot open {location}: {self.port.errorString()}")
            else:
                QMessageBox.critical(self, "Cannot open port",
                                     f"{location}: {self.port.errorString()}{hint}")
            return False
        if not quiet:
            self.log_msg(f"Opened {location} at {baud} 8N1")
        return True

    def _set_baud(self, baud):
        """Change the baud rate of the open port and keep the combo box in sync."""
        self.port.setBaudRate(baud)
        self.baud_combo.setCurrentText(str(baud))

    def toggle_connection(self):
        if self.port.isOpen():
            self.disconnect_port()
            return
        if self._open_port(self.baud_combo.currentData()):
            self.baud_verified = False
            self._reset_detection()
            self._set_connected(True)

    def disconnect_port(self):
        self.poll_timer.stop()
        self.link.abort()
        if self.scanning:
            self._end_scan()
        if self.port.isOpen():
            self.port.close()
            self.log_msg("Port closed")
        self._set_connected(False)

    def _on_port_error(self, err):
        if err != QSerialPort.ResourceError:    # ResourceError = adapter unplugged
            return
        if self.scanning:
            self.log_msg(f"  {self.scan_location} disappeared, skipping it")
            self.link.abort()
            QTimer.singleShot(0, self._scan_next_port)
            return
        self.log_msg("Serial port lost (adapter unplugged?)")
        self.disconnect_port()

    # ---------- reading
    def toggle_polling(self, on):
        self.poll_btn.setText("Stop polling" if on else "Start polling")
        if on:
            self.poll_timer.start(self.interval_spin.value() * 1000)
            self._poll()
        else:
            self.poll_timer.stop()

    def _poll(self):
        self._read_data("poll")

    def _read_data(self, purpose):
        if not self.port.isOpen():
            return
        job = {"kind": "data", "purpose": purpose, "address": self._addr()}
        if not self.link.read(self._addr(), DATA_START, DATA_COUNT, job) and purpose != "poll":
            self._busy_warning()

    def _reset_detection(self):
        """Forget what earlier readings said about fitted sensors (new station/connection)."""
        self.seen_real.clear()
        self.ok_count_since_connect = 0
        for card in self.cards.values():
            card.reset()

    def _update_detection(self, values):
        before = {k for k in OPTIONAL_SENSORS if k not in self.seen_real}
        for key, (looks_idle, why) in OPTIONAL_SENSORS.items():
            if not looks_idle(values):
                self.seen_real.add(key)
            self.cards[key].set_detected(key in self.seen_real, why)
        missing = [k for k in OPTIONAL_SENSORS if k not in self.seen_real]
        labels = {key: label for key, label, _u, _t in FIELDS}
        if self.ok_count_since_connect == 1 and missing:
            self.log_msg("Not detected (reporting idle values): "
                         + ", ".join(labels[k] for k in missing))
        for key in sorted(before - set(missing)):
            if self.ok_count_since_connect > 1:
                self.log_msg(f"{labels[key]} is now reporting values, marked as present")

    # ---------- weather station search (like the vendor's "test baud rate", on every port)
    def _scan_candidates(self):
        """USB serial ports, plus the selected port even if it is not USB."""
        selected = self.port_combo.currentData()
        out = []
        for info in list_serial_ports():
            if info.hasVendorIdentifier() or info.systemLocation() == selected:
                out.append(info.systemLocation())
        return out

    def start_scan(self):
        if self.scanning:                         # second click cancels
            self.log_msg("Search cancelled")
            self.disconnect_port()
            self.refresh_ports()
            return
        self.poll_btn.setChecked(False)
        if self.port.isOpen():
            self.disconnect_port()
        ports = self._scan_candidates()
        if not ports:
            QMessageBox.warning(self, "No port", "Plug in the USB RS485 adapter and press Refresh.")
            return
        self.baud_verified = False
        self.found_stations.clear()
        addr = self._addr()
        self.scan_addresses = [addr] + [a for a in SCAN_ADDRESSES if a != addr]
        current = self.baud_combo.currentData()
        self.scan_bauds = [current] + [b for b in SCAN_BAUDS if b != current]
        self.scan_ports = ports
        self.scanning = True
        self._set_scanning(True)
        self.log_msg("Searching for weather stations on "
                     + ", ".join(self._port_label(p) for p in ports) + "...")
        self._scan_next_port()

    def _set_scanning(self, on):
        self.scan_btn.setText("Stop search" if on else "Find sensor")
        for w in (self.connect_btn, self.port_combo, self.baud_combo, self.addr_spin,
                  self.refresh_btn):
            w.setEnabled(not on)

    def _end_scan(self):
        self.scanning = False
        self.scan_queue.clear()
        self.scan_ports = []
        self.scan_location = None
        self._set_scanning(False)

    def _scan_next_port(self):
        if not self.scanning:
            return
        self.link.abort()
        if self.port.isOpen():
            self.port.close()
        if not self.scan_ports:
            self._finish_scan()
            return
        location = self.scan_location = self.scan_ports.pop(0)
        self.log_msg(f"{self._port_label(location)}:")
        if not self._open_port(self.scan_bauds[0], location, quiet=True):
            QTimer.singleShot(0, self._scan_next_port)
            return
        self.scan_queue = [(b, a) for b in self.scan_bauds for a in self.scan_addresses]
        self._next_scan()

    def _next_scan(self):
        if not self.scanning:
            return
        if not self.scan_queue:
            self.log_msg("  no weather station")
            self._scan_next_port()
            return
        if self.link.busy:
            QTimer.singleShot(100, self._next_scan)
            return
        baud, addr = self.scan_queue.pop(0)
        if self.port.baudRate() != baud:
            self.port.setBaudRate(baud)
            self.log_msg(f"  {baud} baud")
        self.link.read(addr, DATA_START, 1, {"kind": "scan", "address": addr, "baud": baud},
                       SCAN_TIMEOUT_MS)

    def _finish_scan(self):
        self._end_scan()
        self._set_connected(False)
        self.refresh_ports()                      # found stations move to the top, labelled
        if not self.found_stations:
            self.log_msg("No weather station found. Check power (10 to 30 V DC), common GND, "
                          "swap A and B and try again.")
            return
        n = len(self.found_stations)
        self.log_msg(f"Found {n} weather station{'s' if n > 1 else ''}.")
        first = next(iter(self.found_stations))
        self._select_port(first)                  # also sets its baud rate and address
        if self.port_combo.currentData() != first:
            return                                # unplugged in the meantime
        self.log_msg(f"Connecting to Weather Station 1 ({self._port_label(first)})")
        self.toggle_connection()
        if self.port.isOpen():
            self.read_settings(then_read=True)

    # ---------- settings
    def read_settings(self, then_read=False):
        job = {"kind": "settings", "address": self._addr(), "then_read": then_read}
        if not self.link.read(self._addr(), REG_ADDRESS, 2, job):
            self._busy_warning()

    def _confirm(self, title, text):
        return QMessageBox.question(self, title, text) == QMessageBox.Yes

    def write_address(self):
        new = self.new_addr_spin.value()
        if new == self._addr():
            self.log_msg(f"The sensor already uses address {new}")
            return
        if not self._confirm("Change address",
                             f"Change the sensor address from {self._addr()} to {new}?\n\n"
                             "Only one sensor should be connected to the bus."):
            return
        self.poll_btn.setChecked(False)
        job = {"kind": "write_addr", "address": self._addr(), "new": new}
        if not self.link.write(self._addr(), REG_ADDRESS, new, job):
            self._busy_warning()

    def write_baud(self):
        new = self.new_baud_combo.currentData()
        if new == self.port.baudRate():
            self.log_msg(f"The sensor already uses {new} baud")
            return
        if not self._confirm("Change baud rate",
                             f"Change the sensor baud rate from {self.port.baudRate()} to {new}?\n\n"
                             "The app switches to the new rate and checks that the sensor still "
                             "answers. If it does not, power the sensor off and on and use "
                             "Find sensor."):
            return
        self.poll_btn.setChecked(False)
        job = {"kind": "write_baud", "address": self._addr(), "new": new}
        if not self.link.write(self._addr(), REG_BAUD, CODE_FOR_BAUD[new], job):
            self._busy_warning()

    def write_flip(self):
        job = {"kind": "write_reg", "address": self._addr(), "what": "Wind direction mode"}
        if not self.link.write(self._addr(), REG_WIND_DIR_FLIP, self.flip_combo.currentData(), job):
            self._busy_warning()

    def zero_wind(self):
        if not self._confirm("Zero wind speed",
                             "Zero the wind speed only in completely still air (cover the "
                             "sensor or do it indoors).\n\nThe sensor needs about 10 seconds. "
                             "Continue?"):
            return
        self.poll_btn.setChecked(False)
        job = {"kind": "write_reg", "address": self._addr(),
               "what": "Wind speed zeroing", "note": "wait 10 s before the next reading"}
        if not self.link.write(self._addr(), REG_WIND_ZERO, WIND_ZERO_MAGIC, job):
            self._busy_warning()

    def zero_rain(self):
        if not self._confirm("Reset rainfall", "Reset the accumulated rainfall to 0 mm?"):
            return
        job = {"kind": "write_reg", "address": self._addr(), "what": "Rainfall reset"}
        if not self.link.write(self._addr(), REG_RAIN_ZERO, RAIN_ZERO_MAGIC, job):
            self._busy_warning()

    def read_sensitivity(self):
        job = {"kind": "read_sens", "address": self._addr()}
        if not self.link.read(self._addr(), REG_RAIN_SENS, 1, job):
            self._busy_warning()

    def write_sensitivity(self):
        job = {"kind": "write_reg", "address": self._addr(), "what": "Rain sensitivity"}
        if not self.link.write(self._addr(), REG_RAIN_SENS, self.sens_spin.value(), job):
            self._busy_warning()

    # ---------- results
    def _on_traffic(self, direction, data):
        if self.hex_check.isChecked():
            self.log_msg(f"{direction}: {data.hex(' ').upper()}")

    def _on_result(self, job, addr, payload, err):
        kind = job["kind"]
        handler = getattr(self, f"_on_{kind}")
        handler(job, addr, payload, err)

    def _on_scan(self, job, addr, payload, err):
        if not self.scanning:
            return
        if payload is None:
            if err != "timeout, no reply":
                self.log_msg(f"  {job['baud']} baud, address {job['address']}: {err}")
            self._next_scan()
            return
        # the reply carries the station's real address (we may have asked 0xFF or broadcast)
        address = addr if 1 <= addr <= 254 else job["address"]
        number = len(self.found_stations) + 1
        self.found_stations[self.scan_location] = {
            "number": number, "baud": job["baud"], "address": address}
        self.log_msg(f"  Weather Station {number} found: address {address}, {job['baud']} baud")
        self.scan_queue.clear()
        self._scan_next_port()

    def _on_data(self, job, addr, regs, err):
        if regs is None:
            self.fail_count += 1
            self.log_msg(f"Read from address {job['address']} failed: {err}")
            self._update_status()
            return
        self.ok_count += 1
        self.ok_count_since_connect += 1
        values = decode_registers(regs)
        for key, text in format_values(values).items():
            self.cards[key].set_value(text)
        self._update_detection(values)
        now = datetime.datetime.now()
        self._update_status(f"Last reading {now.strftime('%H:%M:%S')}")
        if job["purpose"] != "poll":
            self.log_msg("Reading: " + ", ".join(f"{k}={values[k]}" for k in CSV_COLUMNS))
        if self.csv_writer:
            self.csv_writer.writerow([now.isoformat(timespec="seconds"), addr]
                                     + [values[k] for k in CSV_COLUMNS])
            self.csv_file.flush()

    def _on_settings(self, job, addr, regs, err):
        if job.get("then_read"):                  # first reading right after auto-connect
            QTimer.singleShot(0, lambda: self._read_data("read"))
        if regs is None:
            self.log_msg(f"Reading settings failed: {err}")
            return
        dev_addr, code = regs
        baud = BAUD_CODES.get(code)
        self.baud_verified = baud == self.port.baudRate()
        self.write_baud_btn.setEnabled(self.baud_verified)
        baud_txt = f"{baud} (code {code})" if baud else f"unknown code {code}"
        self.cfg_label.setText(f"Address: {dev_addr}   Baud rate: {baud_txt}")
        self.log_msg(f"Settings: address {dev_addr}, baud rate {baud_txt}")
        if not self.baud_verified:
            self.log_msg("  The reported baud rate code does not match the rate in use, "
                         "so changing the baud rate is disabled for this sensor.")
        self.new_addr_spin.setValue(dev_addr if 1 <= dev_addr <= 254 else self._addr())
        if baud:
            self.new_baud_combo.setCurrentText(str(baud))

    def _on_write_addr(self, job, addr, value, err):
        if value is None:
            self.log_msg(f"Writing the address failed: {err}")
            return
        self.addr_spin.setValue(job["new"])
        self._remember_station(address=job["new"])
        self.log_msg(f"Address changed to {job['new']}, checking...")
        QTimer.singleShot(300, self.read_settings)

    def _on_write_baud(self, job, addr, value, err):
        if value is None:
            self.log_msg(f"Writing the baud rate failed: {err}")
            return
        self._set_baud(job["new"])
        self._remember_station(baud=job["new"])
        self.log_msg(f"Baud rate changed to {job['new']}, checking...")
        QTimer.singleShot(500, self.read_settings)

    def _remember_station(self, **changes):
        """Keep a found station's stored address/baud rate in step with writes to it."""
        station = self.found_stations.get(self.port.portName()) or \
            self.found_stations.get(self.port_combo.currentData())
        if station:
            station.update(changes)

    def _on_write_reg(self, job, addr, value, err):
        if value is None:
            self.log_msg(f"{job['what']}: write failed: {err}")
        else:
            note = f", {job['note']}" if "note" in job else ""
            self.log_msg(f"{job['what']}: done (0x{value:02X}){note}")

    def _on_read_sens(self, job, addr, regs, err):
        if regs is None:
            self.log_msg(f"Reading rain sensitivity failed: {err}")
            return
        self.sens_spin.setValue(max(1, min(255, regs[0])))
        self.log_msg(f"Rain sensitivity: 0x{regs[0]:02X}")

    # ---------- CSV
    def toggle_csv(self, on):
        if on:
            name = f"weather_{datetime.datetime.now():%Y%m%d_%H%M%S}.csv"
            path, _ = QFileDialog.getSaveFileName(self, "Save CSV log", name, "CSV (*.csv)")
            if not path:
                self.csv_btn.setChecked(False)
                return
            self.csv_file = open(path, "w", newline="", encoding="utf-8")
            self.csv_writer = csv.writer(self.csv_file)
            self.csv_writer.writerow(["timestamp", "address"] + CSV_COLUMNS)
            self.csv_btn.setText("Stop CSV log")
            self.log_msg(f"Logging to {path}")
        else:
            if self.csv_file:
                self.csv_file.close()
                self.log_msg("CSV log closed")
            self.csv_file = self.csv_writer = None
            self.csv_btn.setText("Log to CSV...")

    def show_about(self):
        AboutDialog(self).exec()

    def closeEvent(self, event):
        self.toggle_csv(False)
        self.disconnect_port()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setDesktopFileName("weather-station")  # matches the .desktop file (Wayland taskbar icon)
    icon_file = resource_path("weather-station.png")
    if os.path.exists(icon_file):
        app.setWindowIcon(QIcon(icon_file))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
