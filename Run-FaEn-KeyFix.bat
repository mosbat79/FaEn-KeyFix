@echo off
chcp 65001 >nul
cd /d "%~dp0"

py -c "import pyautogui, pyperclip, tkinter" 2>nul
if errorlevel 1 (
    echo Installing required packages...
    py -m pip install -r requirements.txt
    py -c "import pyautogui, pyperclip, tkinter" 2>nul
    if errorlevel 1 (
        echo Could not install the required packages.
        pause
        exit /b 1
    )
)

py -c "import pystray, PIL" 2>nul
if errorlevel 1 (
    echo Installing optional tray icon packages...
    py -m pip install pystray Pillow
)

where pyw >nul 2>nul
if errorlevel 1 (
    py "%~dp0faen_keyfix.py"
) else (
    start "" pyw "%~dp0faen_keyfix.py"
)
