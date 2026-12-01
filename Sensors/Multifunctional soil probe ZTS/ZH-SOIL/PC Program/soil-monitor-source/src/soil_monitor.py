#!/usr/bin/env python3
# ZH-SOIL7 Soil Monitor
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
ZH-SOIL7 Soil Monitor

Reads the ZH-SOIL7 7-in-1 soil sensor over a USB to RS485 adapter (CH340, CP2102,
FT232 and similar) using Modbus-RTU. Runs on Linux, macOS and Windows.

Requirements: Python 3.9+ and PySide6   (pip install PySide6)
Run:          python3 soil_monitor.py
"""

import csv
import datetime
import os
import sys

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFrame, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPlainTextEdit,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

APP_NAME = "ZH-SOIL7 Soil Monitor"
APP_VERSION = "1.0.0"
APP_COPYRIGHT = "Copyright (C) 2026 LaskaKit s.r.o."


def resource_path(name):
    """Locate bundled files both when frozen by PyInstaller and when run from source."""
    base = getattr(sys, "_MEIPASS", None)
    if base is None:
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "packaging")
    return os.path.join(base, name)


# ---------------------------------------------------------------- sensor constants
DEFAULT_ADDRESS = 0x02          # per datasheet
DEFAULT_BAUD = 9600
DATA_START, DATA_COUNT = 0x0000, 8
RESPONSE_TIMEOUT_MS = 1000      # mode 1 needs > 500 ms
MODE2_RETRY_GAP_MS = 150        # mode 2: wake request, then real request 100..200 ms later
FRAME_GAP_MS = 30               # silence that ends a frame
PROBE_ADDRESSES = [DEFAULT_ADDRESS, 0x01, 0x00]
KNOWN_USB_RS485_VIDS = {0x1A86, 0x10C4, 0x0403, 0x067B}  # WCH, Silabs, FTDI, Prolific

# key, label, unit, scale, signed, estimated
FIELDS = [
    ("temperature", "Temperature", "°C", 10, True, False),
    ("moisture", "Moisture", "%", 10, False, False),
    ("ec", "Conductivity", "µS/cm", 1, False, False),
    ("ph", "pH", "", 10, False, False),
    ("salinity", "Salinity", "", 1, False, True),
    ("nitrogen", "Nitrogen", "mg/kg", 1, False, True),
    ("phosphorus", "Phosphorus", "mg/kg", 1, False, True),
    ("potassium", "Potassium", "mg/kg", 1, False, True),
]
# register index for each field (pH is register 7, display order differs)
REGISTER_INDEX = {"temperature": 0, "moisture": 1, "ec": 2, "salinity": 3,
                  "nitrogen": 4, "phosphorus": 5, "potassium": 6, "ph": 7}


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


def decode_registers(regs):
    values = {}
    for key, _label, _unit, scale, signed, _est in FIELDS:
        raw = regs[REGISTER_INDEX[key]]
        if signed and raw >= 0x8000:
            raw -= 0x10000
        values[key] = raw / scale if scale != 1 else raw
    return values


# ---------------------------------------------------------------- Modbus over QSerialPort
class SensorLink(QObject):
    """Asynchronous, one-request-at-a-time Modbus reader with a mode 2 wake retry."""

    finished = Signal(str, int, object, str)   # purpose, address, registers|None, error
    traffic = Signal(str, bytes)               # "TX"/"RX", raw bytes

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

    def read_data(self, address: int, purpose: str):
        if self.busy:
            return False
        self.busy = True
        self._address, self._purpose, self._attempt = address, purpose, 1
        self._send()
        return True

    def _send(self):
        frame = with_crc(bytes([self._address, 0x03, DATA_START >> 8, DATA_START & 0xFF,
                                0x00, DATA_COUNT]))
        self.port.readAll()  # discard stale bytes
        self._buf.clear()
        self.traffic.emit("TX", frame)
        self.port.write(frame)
        self.timeout_timer.start(RESPONSE_TIMEOUT_MS)

    def _on_ready_read(self):
        if not self.busy:
            self.port.readAll()
            return
        self._buf += bytes(self.port.readAll())
        expected = 5 + 2 * DATA_COUNT
        if len(self._buf) >= 5 and self._buf[1] & 0x80:
            expected = 5
        if len(self._buf) >= expected:
            self._on_frame_done()
        else:
            self.gap_timer.start(FRAME_GAP_MS)

    def _on_frame_done(self):
        if not self.busy:
            return
        self.timeout_timer.stop()
        self.gap_timer.stop()
        buf = bytes(self._buf)
        if buf:
            self.traffic.emit("RX", buf)

        if not buf:
            if self._attempt == 1:   # maybe mode 2: that request woke it, ask again
                self._attempt = 2
                QTimer.singleShot(MODE2_RETRY_GAP_MS, self._send)
                return
            return self._finish(None, "timeout, no reply")
        if len(buf) < 5:
            return self._finish(None, "frame too short")
        if crc16(buf[:-2]) != (buf[-2] | buf[-1] << 8):
            return self._finish(None, "CRC error")
        if buf[1] & 0x80:
            return self._finish(None, f"Modbus exception 0x{buf[2]:02X}")
        if buf[1] != 0x03 or buf[2] != 2 * DATA_COUNT or len(buf) != 5 + 2 * DATA_COUNT:
            return self._finish(None, "unexpected reply format")
        regs = [(buf[3 + 2 * i] << 8) | buf[4 + 2 * i] for i in range(DATA_COUNT)]
        self._finish(regs, "", reply_address=buf[0])

    def _finish(self, regs, err, reply_address=None):
        self.busy = False
        addr = reply_address if reply_address is not None else self._address
        self.finished.emit(self._purpose, addr, regs, err)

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
            "<p>Reads the ZH-SOIL7 soil sensor over a USB to RS485 adapter (Modbus-RTU).</p>"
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
    def __init__(self, label, unit, estimated):
        super().__init__()
        self.setFrameShape(QFrame.StyledPanel)
        self.setMinimumWidth(170)
        lay = QVBoxLayout(self)
        title = QLabel(label + ("  (est.)" if estimated else ""))
        title.setStyleSheet("color: palette(mid);" if estimated else "")
        self.value = QLabel("--")
        f = QFont()
        f.setPointSize(22)
        f.setBold(True)
        self.value.setFont(f)
        self.unit = unit
        lay.addWidget(title)
        lay.addWidget(self.value)
        if estimated:
            self.setToolTip("Not measured directly. The sensor estimates this from conductivity.")

    def set_value(self, text):
        self.value.setText(f"{text} {self.unit}".strip())


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.port = QSerialPort(self)
        self.port.errorOccurred.connect(self._on_port_error)
        self.link = SensorLink(self.port)
        self.link.finished.connect(self._on_result)
        self.link.traffic.connect(self._on_traffic)
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self._poll)
        self.probe_queue = []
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
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_ports)
        self.baud_combo = QComboBox()
        for b in (1200, 2400, 4800, 9600, 19200, 38400):
            self.baud_combo.addItem(str(b), b)
        self.baud_combo.setCurrentText(str(DEFAULT_BAUD))
        self.addr_spin = QSpinBox()
        self.addr_spin.setRange(0, 247)
        self.addr_spin.setValue(DEFAULT_ADDRESS)
        self.addr_spin.setToolTip("0 = broadcast (only works with a single sensor on the bus)")
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self.toggle_connection)
        self.probe_btn = QPushButton("Find sensor")
        self.probe_btn.setToolTip(f"Tries addresses {', '.join(hex(a) for a in PROBE_ADDRESSES)}")
        self.probe_btn.clicked.connect(self.start_probe)
        for w in (QLabel("Port"), self.port_combo, refresh, QLabel("Baud"), self.baud_combo,
                  QLabel("Address"), self.addr_spin, self.probe_btn, self.connect_btn):
            cl.addWidget(w)
        cl.addStretch()
        root.addWidget(conn)

        ctl = QHBoxLayout()
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(1, 3600)
        self.interval_spin.setValue(3)
        self.interval_spin.setSuffix(" s")
        self.interval_spin.valueChanged.connect(
            lambda v: self.poll_timer.setInterval(v * 1000))
        self.poll_btn = QPushButton("Start polling")
        self.poll_btn.setCheckable(True)
        self.poll_btn.toggled.connect(self.toggle_polling)
        self.read_btn = QPushButton("Read once")
        self.read_btn.clicked.connect(lambda: self._request("read"))
        self.csv_btn = QPushButton("Log to CSV...")
        self.csv_btn.setCheckable(True)
        self.csv_btn.toggled.connect(self.toggle_csv)
        for w in (QLabel("Interval"), self.interval_spin, self.poll_btn, self.read_btn, self.csv_btn):
            ctl.addWidget(w)
        ctl.addStretch()
        about_btn = QPushButton("About")
        about_btn.clicked.connect(self.show_about)
        ctl.addWidget(about_btn)
        root.addLayout(ctl)

        grid = QGridLayout()
        self.cards = {}
        for i, (key, label, unit, _s, _sg, est) in enumerate(FIELDS):
            card = ValueCard(label, unit, est)
            self.cards[key] = card
            grid.addWidget(card, i // 4, i % 4)
        root.addLayout(grid)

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
        self.resize(900, 620)

    # ---------- helpers
    def log_msg(self, text):
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.log.appendPlainText(f"{ts}  {text}")

    def _set_connected(self, on):
        self.connect_btn.setText("Disconnect" if on else "Connect")
        for w in (self.poll_btn, self.read_btn, self.probe_btn):
            w.setEnabled(on)
        for w in (self.port_combo, self.baud_combo):
            w.setEnabled(not on)
        if not on and self.poll_btn.isChecked():
            self.poll_btn.setChecked(False)

    def _update_status(self, extra=""):
        self.statusBar().showMessage(
            f"OK {self.ok_count}   Failed {self.fail_count}   {extra}")

    # ---------- ports
    def refresh_ports(self):
        self.port_combo.clear()
        preferred = -1
        for info in QSerialPortInfo.availablePorts():
            desc = info.description() or info.manufacturer() or "serial port"
            self.port_combo.addItem(f"{info.portName()}  ({desc})", info.systemLocation())
            if info.hasVendorIdentifier() and info.vendorIdentifier() in KNOWN_USB_RS485_VIDS \
                    and preferred < 0:
                preferred = self.port_combo.count() - 1
        if preferred >= 0:
            self.port_combo.setCurrentIndex(preferred)
        if self.port_combo.count() == 0:
            self.port_combo.addItem("No serial ports found", None)

    def toggle_connection(self):
        if self.port.isOpen():
            self.disconnect_port()
            return
        location = self.port_combo.currentData()
        if not location:
            QMessageBox.warning(self, "No port", "Plug in the USB RS485 adapter and press Refresh.")
            return
        self.port.setPortName(location)
        self.port.setBaudRate(self.baud_combo.currentData())
        self.port.setDataBits(QSerialPort.Data8)
        self.port.setParity(QSerialPort.NoParity)
        self.port.setStopBits(QSerialPort.OneStop)
        self.port.setFlowControl(QSerialPort.NoFlowControl)
        if not self.port.open(QSerialPort.ReadWrite):
            hint = ""
            if sys.platform.startswith("linux"):
                hint = ("\n\nOn Linux, make sure your user is in the 'dialout' group:\n"
                        "sudo usermod -aG dialout $USER   (then log out and back in)")
            QMessageBox.critical(self, "Cannot open port",
                                 f"{location}: {self.port.errorString()}{hint}")
            return
        self.log_msg(f"Opened {location} at {self.port.baudRate()} 8N1")
        self._set_connected(True)

    def disconnect_port(self):
        self.poll_timer.stop()
        self.link.abort()
        self.probe_queue.clear()
        if self.port.isOpen():
            self.port.close()
            self.log_msg("Port closed")
        self._set_connected(False)

    def _on_port_error(self, err):
        if err == QSerialPort.ResourceError:   # adapter unplugged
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
        self._request("poll")

    def _request(self, purpose, address=None):
        if not self.port.isOpen():
            return
        addr = self.addr_spin.value() if address is None else address
        if not self.link.read_data(addr, purpose) and purpose != "poll":
            self.log_msg("Busy, previous request still running")

    def start_probe(self):
        self.poll_btn.setChecked(False)
        self.probe_queue = list(PROBE_ADDRESSES)
        self.log_msg("Searching for sensor...")
        self._next_probe()

    def _next_probe(self):
        if not self.probe_queue:
            self.log_msg("No sensor found. Check power (3.3 to 24 V), A/B wiring and baud rate.")
            return
        addr = self.probe_queue.pop(0)
        self.log_msg(f"  trying address 0x{addr:02X}")
        if not self.link.read_data(addr, "probe"):
            QTimer.singleShot(200, lambda: (self.probe_queue.insert(0, addr), self._next_probe()))

    def _on_traffic(self, direction, data):
        if self.hex_check.isChecked():
            self.log_msg(f"{direction}: {data.hex(' ').upper()}")

    def _on_result(self, purpose, addr, regs, err):
        if purpose == "probe":
            if regs is None:
                self.log_msg(f"  0x{addr:02X}: {err}")
                self._next_probe()
                return
            self.probe_queue.clear()
            self.addr_spin.setValue(addr)
            note = " (sensor replied to broadcast)" if addr == 0 else ""
            self.log_msg(f"Sensor found at address 0x{addr:02X}{note}")

        if regs is None:
            self.fail_count += 1
            self.log_msg(f"Read from 0x{addr:02X} failed: {err}")
            self._update_status()
            return

        self.ok_count += 1
        values = decode_registers(regs)
        for key, *_ in FIELDS:
            v = values[key]
            self.cards[key].set_value(f"{v:.1f}" if isinstance(v, float) else str(v))
        now = datetime.datetime.now()
        self._update_status(f"Last reading {now.strftime('%H:%M:%S')}")
        if purpose != "poll":
            self.log_msg("Reading: " + ", ".join(f"{k}={values[k]}" for k, *_ in FIELDS))
        if self.csv_writer:
            self.csv_writer.writerow([now.isoformat(timespec="seconds"), addr]
                                     + [values[k] for k, *_ in FIELDS])
            self.csv_file.flush()

    # ---------- CSV
    def toggle_csv(self, on):
        if on:
            name = f"soil_{datetime.datetime.now():%Y%m%d_%H%M%S}.csv"
            path, _ = QFileDialog.getSaveFileName(self, "Save CSV log", name, "CSV (*.csv)")
            if not path:
                self.csv_btn.setChecked(False)
                return
            self.csv_file = open(path, "w", newline="", encoding="utf-8")
            self.csv_writer = csv.writer(self.csv_file)
            self.csv_writer.writerow(["timestamp", "address"] + [k for k, *_ in FIELDS])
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
    app.setDesktopFileName("soil-monitor")  # matches the .desktop file (Wayland taskbar icon)
    icon_file = resource_path("soil-monitor.png")
    if os.path.exists(icon_file):
        app.setWindowIcon(QIcon(icon_file))
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
