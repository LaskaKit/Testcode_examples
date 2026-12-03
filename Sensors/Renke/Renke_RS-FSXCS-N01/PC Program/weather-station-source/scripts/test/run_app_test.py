#!/usr/bin/env python3
"""
Drives the real app against simulated stations: presses "Find sensor", waits for the
search to finish, saves screenshots and prints the port list and log.

    run_app_test.py <src dir> <outdir> <port path>...
"""
import os
import sys

SRC, OUT = sys.argv[1], sys.argv[2]
PORTS = [os.path.abspath(p) for p in sys.argv[3:]]
sys.path.insert(0, os.path.join(SRC, "src"))
import weather_station as ws                          # noqa: E402
from PySide6.QtCore import QTimer                      # noqa: E402
from PySide6.QtSerialPort import QSerialPortInfo      # noqa: E402
from PySide6.QtWidgets import QApplication            # noqa: E402

# ptys are not listed by QSerialPortInfo and have no USB vendor ID, so feed them in
class FakeInfo:
    """Stands in for QSerialPortInfo, which cannot describe a pty."""
    def __init__(self, path):
        self.path = path
    def portName(self): return os.path.basename(self.path)
    def systemLocation(self): return self.path
    def description(self): return "USB2.0-Serial"
    def manufacturer(self): return "wch.cn"
    def hasVendorIdentifier(self): return True
    def vendorIdentifier(self): return 0x1A86


ws.list_serial_ports = lambda: [FakeInfo(p) for p in PORTS]
ws.QMessageBox.warning = ws.QMessageBox.critical = staticmethod(
    lambda *a: print("DIALOG:", a[1:]))
ws.MainWindow._scan_candidates = lambda self: list(PORTS)

app = QApplication(sys.argv)
win = ws.MainWindow()
win.show()
os.makedirs(OUT, exist_ok=True)


def dump(tag):
    win.grab().save(os.path.join(OUT, f"{tag}.png"))
    items = [win.port_combo.itemText(i) for i in range(win.port_combo.count())]
    print(f"== {tag}")
    print("ports:", items)
    print("selected:", win.port_combo.currentText(), "| open:", win.port.isOpen(),
          "| baud:", win.baud_combo.currentText(), "| address:", win.addr_spin.value())
    print("greyed:", sorted(k for k, c in win.cards.items() if not c.value.isEnabled()))


def wait_done(then, tries=0):
    if win.scanning and tries < 600:
        QTimer.singleShot(200, lambda: wait_done(then, tries + 1))
    else:
        QTimer.singleShot(1500, then)


def after_search():
    dump("after_search")
    # Station 2 selected by hand: baud/address should follow it
    win.disconnect_port()
    win.port_combo.setCurrentIndex(1)
    win.toggle_connection()
    win._read_data("read")
    QTimer.singleShot(1500, after_station2)


def after_station2():
    dump("station2")
    print("---- log")
    print(win.log.toPlainText())
    app.quit()


QTimer.singleShot(500, lambda: (dump("start"), win.start_scan(), wait_done(after_search)))
app.exec()
