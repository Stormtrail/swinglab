#!/usr/bin/env bash
# Build Shanktuary Swing Lab with Nuitka (compiled C binary).
#
# Usage:
#   ./build-nuitka.sh              # standalone folder
#   ./build-nuitka.sh --onefile    # single executable
#
# Requires: pip install nuitka ordered-set
#           A C compiler (gcc/clang)
set -euo pipefail

APP_NAME="ShanktaurySwingLab"
OUTPUT_DIR="dist"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Detect platform-specific options
PLATFORM_ARGS=""
ICON_ARG=""

case "$(uname -s)" in
    Linux*)
        PLATFORM_ARGS="--noinclude-custom-mode=hid:error"
        if [ -f assets/wbb-golf.ico ]; then
            ICON_ARG="--linux-icon=assets/wbb-golf.ico"
        fi
        ;;
    Darwin*)
        PLATFORM_ARGS="--noinclude-custom-mode=hid:error --noinclude-custom-mode=evdev:error"
        if [ -f assets/wbb-golf.icns ]; then
            ICON_ARG="--macos-app-icon=assets/wbb-golf.icns"
        fi
        ;;
    MINGW*|MSYS*|CYGWIN*)
        PLATFORM_ARGS="--noinclude-custom-mode=evdev:error"
        if [ -f assets/wbb-golf.ico ]; then
            ICON_ARG="--windows-icon-from-ico=assets/wbb-golf.ico"
        fi
        ;;
esac

# Check for --onefile flag
MODE="--mode=standalone"
if [[ "${1:-}" == "--onefile" ]]; then
    MODE="--mode=onefile"
    echo "Building single-file executable..."
else
    echo "Building standalone folder..."
fi

# Get version from pyproject.toml
VERSION=$(python3 -c "
import re
with open('pyproject.toml') as f:
    m = re.search(r'version\s*=\s*\"(.+?)\"', f.read())
    print(m.group(1) if m else '0.0.0')
")
echo "Version: $VERSION"

python3 -m nuitka \
    $MODE \
    --enable-plugins=pyside6 \
    --include-package=pyqtgraph \
    --include-package=wbb_golf \
    --include-package-data=wbb_golf \
    --include-data-dir=wbb_golf/coach/data=wbb_golf/coach/data \
    --include-data-files=wbb_golf/obs/overlay.html=wbb_golf/obs/overlay.html \
    --noinclude-custom-mode=tkinter:error \
    --noinclude-custom-mode=unittest:error \
    --noinclude-custom-mode=test:error \
    $PLATFORM_ARGS \
    $ICON_ARG \
    --windows-console-mode=disable \
    --company-name="Shanktuary" \
    --product-name="Shanktuary Swing Lab" \
    --product-version="$VERSION" \
    --file-version="$VERSION" \
    --output-dir="$OUTPUT_DIR" \
    --output-filename="$APP_NAME" \
    --remove-output \
    --assume-yes-for-downloads \
    run.py

echo ""
echo "Build complete: $OUTPUT_DIR/"
ls -lh "$OUTPUT_DIR/$APP_NAME"* 2>/dev/null || ls -lh "$OUTPUT_DIR/run.dist/" 2>/dev/null || true
