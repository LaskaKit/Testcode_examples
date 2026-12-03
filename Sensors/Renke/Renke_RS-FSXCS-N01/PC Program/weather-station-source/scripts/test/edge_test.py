import os, sys
SRC = sys.argv[1]
PORTS = [os.path.abspath(p) for p in sys.argv[2:]]
sys.path.insert(0, os.path.join(SRC, "src"))
import weather_station as ws
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
class FakeInfo:
    def __init__(s, p): s.p = p
    def portName(s): return os.path.basename(s.p)
    def systemLocation(s): return s.p
    def description(s): return "USB2.0-Serial"
    def manufacturer(s): return ""
    def hasVendorIdentifier(s): return True
    def vendorIdentifier(s): return 0x1A86
ws.list_serial_ports = lambda: [FakeInfo(p) for p in PORTS]
ws.MainWindow._scan_candidates = lambda self: list(PORTS)
app = QApplication(sys.argv); win = ws.MainWindow()
def greyed(): return sorted(k for k, c in win.cards.items() if not c.value.isEnabled())
# 1. detection: idle first, then rain starts
win._reset_detection()
idle = ws.decode_registers([20,1,0,0,500,200,300,0,0,1000,0,0,0,0,0,0])
win.ok_count_since_connect = 1; win._update_detection(idle); print("idle:", greyed())
rain = ws.decode_registers([20,1,0,0,500,200,300,0,0,1000,0,0,0,5,0,0])
win.ok_count_since_connect = 2; win._update_detection(rain); print("after rain:", greyed())
win.ok_count_since_connect = 3; win._update_detection(idle); print("rain stops again (stays present):", greyed())
print(win.cards["noise"].toolTip())
# 2. cancel mid-search
def cancel():
    print("scanning before cancel:", win.scanning, "port open:", win.port.isOpen())
    win.start_scan()
    print("after cancel: scanning", win.scanning, "| open", win.port.isOpen(), "| button", win.scan_btn.text(),
          "| connect enabled", win.connect_btn.isEnabled(), "| combo enabled", win.port_combo.isEnabled())
    print([win.port_combo.itemText(i) for i in range(win.port_combo.count())])
    app.quit()
win.start_scan(); QTimer.singleShot(3000, cancel); app.exec()
