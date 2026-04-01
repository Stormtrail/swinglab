# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onefile spec for the Shanktuary Swing Lab launcher."""

import os
import sys

block_cipher = None

a = Analysis(
    ["launcher.py"],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6", "mediapipe", "numpy", "cv2", "pyqtgraph",
        "scipy", "matplotlib", "pandas", "PIL", "hid", "evdev",
        "zeroconf", "sounddevice",
    ],
    noarchive=False,
    cipher=block_cipher,
)

pyz = PYZ(a.pure, cipher=block_cipher)

exe_kwargs = dict(
    name="ShanktauryLauncher",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # no console flash on startup
)

icon_path = os.path.join("assets", "wbb-golf.ico")
if os.path.exists(icon_path):
    exe_kwargs["icon"] = icon_path

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    **exe_kwargs,
)
