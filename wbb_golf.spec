# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Shanktuary Swing Lab (cross-platform)."""

import os
import sys
from PyInstaller.utils.hooks import collect_dynamic_libs

block_cipher = None

# --- Platform-specific configuration ---

binaries = []
hiddenimports = []
excludes = []
icon_path = None

if sys.platform == "win32":
    # The 'hid' package loads hidapi.dll via ctypes at runtime.
    # collect_dynamic_libs won't find it, so locate it manually.
    import hid as _hid
    _hid_dir = os.path.dirname(_hid.__file__)
    _dll_candidates = [
        os.path.join(_hid_dir, "hidapi.dll"),
        os.path.join(_hid_dir, "libhidapi-0.dll"),
    ]
    for _dll in _dll_candidates:
        if os.path.exists(_dll):
            binaries.append((_dll, "."))
    hiddenimports = ["hid"]
    excludes = ["evdev"]
    icon_path = os.path.join("assets", "wbb-golf.ico")

elif sys.platform == "linux":
    hiddenimports = ["evdev"]
    excludes = ["hid"]

elif sys.platform == "darwin":
    excludes = ["hid", "evdev"]
    icns_path = os.path.join("assets", "wbb-golf.icns")
    if os.path.exists(icns_path):
        icon_path = icns_path

# --- Analysis ---

a = Analysis(
    ["run.py"],
    pathex=[],
    binaries=binaries,
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, cipher=block_cipher)

# --- EXE (all platforms) ---

exe_kwargs = dict(
    name="ShanktaurySwingLab",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
)
if icon_path:
    exe_kwargs["icon"] = icon_path

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    **exe_kwargs,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="ShanktaurySwingLab",
)

# --- macOS .app bundle ---

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="ShanktaurySwingLab.app",
        icon=icon_path,
        bundle_identifier="com.shanktuary.swinglab",
    )
