@echo off
REM Build Shanktuary Swing Lab with Nuitka (compiled C binary).
REM
REM Usage:
REM   build-nuitka.bat              standalone folder
REM   build-nuitka.bat --onefile    single executable
REM
REM Requires: pip install nuitka ordered-set
REM           Visual Studio Build Tools (C compiler)

setlocal

set APP_NAME=ShanktaurySwingLab
set OUTPUT_DIR=dist

set MODE=--mode=standalone
if "%~1"=="--onefile" (
    set MODE=--mode=onefile
    echo Building single-file executable...
) else (
    echo Building standalone folder...
)

REM Get version from pyproject.toml
for /f "tokens=*" %%v in ('python -c "import re; f=open('pyproject.toml').read(); m=re.search(r'version\s*=\s*\"(.+?)\"',f); print(m.group(1) if m else '0.0.0')"') do set VERSION=%%v
echo Version: %VERSION%

python -m nuitka ^
    %MODE% ^
    --enable-plugins=pyside6 ^
    --include-package=pyqtgraph ^
    --include-package=wbb_golf ^
    --include-package-data=wbb_golf ^
    --include-data-dir=wbb_golf/coach/data=wbb_golf/coach/data ^
    --include-data-files=wbb_golf/obs/overlay.html=wbb_golf/obs/overlay.html ^
    --noinclude-custom-mode=tkinter:error ^
    --noinclude-custom-mode=unittest:error ^
    --noinclude-custom-mode=test:error ^
    --noinclude-custom-mode=evdev:error ^
    --windows-icon-from-ico=assets/wbb-golf.ico ^
    --windows-console-mode=disable ^
    --company-name="Shanktuary" ^
    --product-name="Shanktuary Swing Lab" ^
    --product-version="%VERSION%" ^
    --file-version="%VERSION%" ^
    --output-dir=%OUTPUT_DIR% ^
    --output-filename=%APP_NAME%.exe ^
    --remove-output ^
    --assume-yes-for-downloads ^
    run.py

echo.
echo Build complete: %OUTPUT_DIR%\
dir %OUTPUT_DIR%\%APP_NAME%* 2>nul

endlocal
