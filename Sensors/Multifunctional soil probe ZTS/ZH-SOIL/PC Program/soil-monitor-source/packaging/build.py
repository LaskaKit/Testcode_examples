#!/usr/bin/env python3
"""
Builds a standalone executable for Windows or macOS with PyInstaller.
(On Linux use packaging/build_appimage.sh instead.)

    pip install -r requirements.txt pyinstaller pillow
    python packaging/build.py

Output:
  Windows: dist/ZH-SOIL7_Soil_Monitor-<version>-windows-x64.exe   (single portable file)
  macOS:   dist/ZH-SOIL7_Soil_Monitor-<version>-macos-<arch>.zip  (contains the .app)
"""
import os
import platform
import re
import shutil
import subprocess
import sys

import PyInstaller.__main__

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "src", "soil_monitor.py")
ICON_PNG = os.path.join(ROOT, "packaging", "soil-monitor.png")
DIST = os.path.join(ROOT, "dist")
BUILD = os.path.join(ROOT, "build")

with open(SRC, encoding="utf-8") as f:
    VERSION = re.search(r'APP_VERSION = "(.+?)"', f.read()).group(1)

common = [
    SRC,
    "--noconfirm", "--clean", "--windowed",
    "--workpath", os.path.join(BUILD, "pyi-work"),
    "--specpath", BUILD,
    "--add-data", f"{ICON_PNG}{os.pathsep}.",
    "--add-data", f"{os.path.join(ROOT, 'packaging', 'laskakit-logo.png')}{os.pathsep}.",
    "--icon", ICON_PNG,              # Pillow converts it to .ico / .icns
    "--exclude-module", "tkinter",
]

if sys.platform == "win32":
    name = "SoilMonitor"
    PyInstaller.__main__.run(common + ["--onefile", "--name", name,
                                       "--distpath", os.path.join(BUILD, "out")])
    os.makedirs(DIST, exist_ok=True)
    final = os.path.join(DIST, f"ZH-SOIL7_Soil_Monitor-{VERSION}-windows-x64.exe")
    shutil.copy2(os.path.join(BUILD, "out", name + ".exe"), final)

elif sys.platform == "darwin":
    name = "ZH-SOIL7 Soil Monitor"
    PyInstaller.__main__.run(common + ["--onedir", "--name", name,
                                       "--osx-bundle-identifier", "cz.laskakit.soilmonitor",
                                       "--distpath", os.path.join(BUILD, "out")])
    os.makedirs(DIST, exist_ok=True)
    arch = platform.machine()  # arm64 or x86_64
    final = os.path.join(DIST, f"ZH-SOIL7_Soil_Monitor-{VERSION}-macos-{arch}.zip")
    # ditto keeps the bundle's symlinks and metadata intact
    subprocess.run(["ditto", "-c", "-k", "--keepParent",
                    os.path.join(BUILD, "out", name + ".app"), final], check=True)

else:
    sys.exit("On Linux, run packaging/build_appimage.sh")

print(f"==> Done: {final}")
