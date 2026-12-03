#!/usr/bin/env python3
"""
Strip a pip-installed PySide6 (Essentials + Addons) down to what the weather
station app needs: QtCore, QtGui, QtWidgets, QtSerialPort, the platform plugins
for the target OS, and the transitive closure of the Qt libraries they link to.

    prune_pyside.py <site-packages dir> <linux|macos>
"""
import os
import re
import shutil
import subprocess
import sys

SP, TARGET = sys.argv[1], sys.argv[2]
PS = os.path.join(SP, "PySide6")
QT = os.path.join(PS, "Qt")

PY_MODULES = ["QtCore", "QtGui", "QtWidgets", "QtSerialPort"]

PLUGINS = {
    "linux": {
        "platforms": ["libqxcb.so", "libqwayland-generic.so", "libqwayland-egl.so",
                      "libqoffscreen.so", "libqminimal.so"],
        "xcbglintegrations": "*",
        "wayland-decoration-client": "*",
        "wayland-graphics-integration-client": ["libqt-plugin-wayland-egl.so",
                                                "libdmabuf-server.so", "libshm-emulation-server.so",
                                                "libdrm-egl-server.so"],
        "wayland-shell-integration": ["libxdg-shell.so"],
        "platforminputcontexts": ["libcomposeplatforminputcontextplugin.so",
                                  "libibusplatforminputcontextplugin.so"],
        "platformthemes": ["libqxdgdesktopportal.so", "libqgtk3.so"],
        "imageformats": ["libqsvg.so", "libqico.so"],
        "iconengines": ["libqsvgicon.so"],
    },
    "macos": {
        "platforms": ["libqcocoa.dylib", "libqoffscreen.dylib", "libqminimal.dylib"],
        "styles": "*",
        "imageformats": ["libqsvg.dylib", "libqico.dylib", "libqmacheif.dylib", "libqmacjp2.dylib"],
        "iconengines": ["libqsvgicon.dylib"],
        "permissions": "*",
    },
}[TARGET]


def rm(path):
    if os.path.islink(path) or os.path.isfile(path):
        os.remove(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)


# ---------------------------------------------------------------- dependency readers
def deps_elf(path):
    out = subprocess.run(["readelf", "-d", path], capture_output=True, text=True).stdout
    return re.findall(r"\(NEEDED\).*\[(.+?)\]", out)


def deps_macho(path):
    from macholib.MachO import MachO
    names = set()
    for header in MachO(path).headers:
        for _lc, _cmd, data in header.walkRelocatables():
            names.add(data)
    # "@rpath/QtCore.framework/Versions/A/QtCore" -> "QtCore.framework"
    out = []
    for n in names:
        m = re.search(r"([^/]+\.framework)/", n)
        out.append(m.group(1) if m else os.path.basename(n))
    return out


deps = deps_elf if TARGET == "linux" else deps_macho

# ---------------------------------------------------------------- Python side
keep_top = {"__init__.py", "_config.py", "_git_pyside_version.py", "support", "Qt",
            "py.typed", "qt.conf"}
for entry in os.listdir(PS):
    base = entry.split(".")[0]
    if entry in keep_top or entry.startswith("libpyside6.") or \
            (base in PY_MODULES and not entry.endswith(".pyi")):
        continue
    rm(os.path.join(PS, entry))

# ---------------------------------------------------------------- Qt side
for entry in os.listdir(QT):
    if entry not in ("lib", "plugins", "translations"):
        rm(os.path.join(QT, entry))

tr = os.path.join(QT, "translations")
if os.path.isdir(tr):
    for f in os.listdir(tr):
        if not f.startswith("qtbase_"):
            rm(os.path.join(tr, f))

plugdir = os.path.join(QT, "plugins")
for cat in os.listdir(plugdir):
    want = PLUGINS.get(cat)
    if want is None:
        rm(os.path.join(plugdir, cat))
        continue
    if want == "*":
        continue
    for f in os.listdir(os.path.join(plugdir, cat)):
        if f not in want:
            rm(os.path.join(plugdir, cat, f))

# roots of the closure: python extension modules + kept plugins + shiboken
roots = []
for f in os.listdir(PS):
    p = os.path.join(PS, f)
    if os.path.isfile(p) and (".so" in f or f.endswith(".dylib")):
        roots.append(p)
shib = os.path.join(SP, "shiboken6")
for f in os.listdir(shib):
    if ".so" in f or f.endswith(".dylib"):
        roots.append(os.path.join(shib, f))
for dp, _dn, fn in os.walk(plugdir):
    roots += [os.path.join(dp, f) for f in fn]

libdir = os.path.join(QT, "lib")


def lib_path(name):
    """Map a dependency name to the file in Qt/lib, or None if it is a system library."""
    if TARGET == "linux":
        p = os.path.join(libdir, name)
        return p if os.path.exists(p) else None
    fw = os.path.join(libdir, name)
    if name.endswith(".framework") and os.path.isdir(fw):
        return os.path.join(fw, "Versions", "A", name[:-len(".framework")])
    p = os.path.join(libdir, name)
    return p if os.path.exists(p) else None


needed = set()     # names in Qt/lib to keep
todo = list(roots)
seen = set()
while todo:
    f = todo.pop()
    if f in seen:
        continue
    seen.add(f)
    for d in deps(f):
        lp = lib_path(d)
        if lp and d not in needed:
            needed.add(d)
            todo.append(lp)

# delete unneeded libs (and dangling symlinks on Linux)
for entry in os.listdir(libdir):
    p = os.path.join(libdir, entry)
    if TARGET == "linux":
        real = os.path.basename(os.path.realpath(p))
        keep = entry in needed or any(real == os.path.basename(os.path.realpath(os.path.join(libdir, n)))
                                      for n in needed)
    else:
        keep = entry in needed
    if not keep:
        rm(p)

print("Kept Qt libraries:", ", ".join(sorted(needed)))

# report system libraries the kept files expect
system = set()
for dp, _dn, fn in os.walk(PS):
    for f in fn:
        p = os.path.join(dp, f)
        if os.path.islink(p) or not (".so" in f or f.endswith(".dylib") or "." not in f):
            continue
        try:
            for d in deps(p):
                if not lib_path(d) and not d.startswith("libpyside6") and not d.startswith("libshiboken6"):
                    system.add(d)
        except Exception:
            pass
print("System libraries expected:", " ".join(sorted(system)))
