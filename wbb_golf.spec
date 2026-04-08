# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Shanktuary Swing Lab (cross-platform)."""

import os
import sys
from PyInstaller.utils.hooks import collect_dynamic_libs, collect_data_files, collect_submodules

block_cipher = None

# --- MediaPipe native bindings (pose model needs mediapipe.tasks.c) ---

mp_binaries = []
mp_datas = []
mp_hiddenimports = []
try:
    mp_binaries = collect_dynamic_libs("mediapipe")
    mp_datas = collect_data_files("mediapipe")
    mp_hiddenimports = collect_submodules("mediapipe.tasks")
except Exception:
    pass  # mediapipe not installed — camera/pose features will be unavailable

# --- Platform-specific configuration ---

binaries = mp_binaries
hiddenimports = mp_hiddenimports + ["pydantic_core"]
excludes = []
icon_path = None

if sys.platform == "win32":
    binaries += collect_dynamic_libs("hid")
    hiddenimports += ["hid"]
    excludes = ["evdev"]
    icon_path = os.path.join("assets", "wbb-golf.ico")

elif sys.platform == "linux":
    hiddenimports += ["evdev"]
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
    datas=[
        ("VERSION", "."),
        (os.path.join("wbb_golf", "coach", "data", "*.json"), os.path.join("wbb_golf", "coach", "data")),
        (os.path.join("wbb_golf", "obs", "overlay.html"), os.path.join("wbb_golf", "obs")),
    ] + mp_datas,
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
