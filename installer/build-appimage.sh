#!/usr/bin/env bash
# Build an AppImage from PyInstaller output.
# Expects: dist/ShanktaurySwingLab/ already built by pyinstaller.
set -euo pipefail

APP_NAME="ShanktaurySwingLab"
PYINSTALLER_DIR="dist/${APP_NAME}"
APPDIR="dist/${APP_NAME}.AppDir"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

if [ ! -d "$PYINSTALLER_DIR" ]; then
  echo "Error: $PYINSTALLER_DIR not found. Run pyinstaller first." >&2
  exit 1
fi

# --- Set up AppDir structure ---
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/icons/hicolor/256x256/apps"

# Copy PyInstaller output into usr/bin
cp -a "$PYINSTALLER_DIR"/. "$APPDIR/usr/bin/"

# Desktop file
cp "$SCRIPT_DIR/${APP_NAME}.desktop" "$APPDIR/${APP_NAME}.desktop"

# Icon — use the .ico converted to png, or a placeholder
if command -v convert &>/dev/null && [ -f assets/wbb-golf.ico ]; then
  convert "assets/wbb-golf.ico[0]" -resize 256x256 "$APPDIR/${APP_NAME}.png"
elif [ -f assets/wbb-golf.ico ]; then
  # Fallback: copy ico as-is (most AppImage tools tolerate this)
  cp assets/wbb-golf.ico "$APPDIR/${APP_NAME}.png"
fi

# Also place icon in hicolor for desktop integration
if [ -f "$APPDIR/${APP_NAME}.png" ]; then
  cp "$APPDIR/${APP_NAME}.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/"
fi

# AppRun entry point
cat > "$APPDIR/AppRun" << 'APPRUN'
#!/bin/bash
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/ShanktaurySwingLab" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

# --- Download appimagetool ---
ARCH="$(uname -m)"
TOOL="appimagetool-${ARCH}.AppImage"
if [ ! -f "$TOOL" ]; then
  curl -fSL "https://github.com/AppImage/appimagetool/releases/download/continuous/${TOOL}" -o "$TOOL"
  chmod +x "$TOOL"
fi

# --- Build AppImage ---
ARCH="$ARCH" ./"$TOOL" "$APPDIR" "dist/${APP_NAME}-${ARCH}.AppImage"

echo "AppImage created: dist/${APP_NAME}-${ARCH}.AppImage"
