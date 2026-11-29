# FaEn KeyFix 2.1

A Windows utility for converting Persian/English text typed with the wrong keyboard layout.

Version 2.1 retains the converter and settings UI from 2.0 and uses a small native C# helper for text selection, copy, and paste. The helper is built with the .NET Framework C# compiler.

## Requirements

- Windows 10 or Windows 11
- Python 3.9+ with tkinter
- Python packages in `requirements.txt`
- For building the helper: the .NET Framework 4.x C# compiler (`csc.exe`)

## Run from source

1. Download all repository files into one folder.
2. Run `build_native_helper.bat`.
3. Confirm that `FaEnKeyFix.Native.exe` was created in the same folder.
4. Install Python dependencies:

   ```bat
   py -m pip install -r requirements.txt
   ```

5. Start the application:

   ```bat
   pyw faen_keyfix.py
   ```

Keep `FaEnKeyFix.Native.exe` beside `faen_keyfix.py`. If the compiler is not found, install the .NET Framework 4.x developer/build tools and run the batch file again.

## Command line

```bat
py faen_keyfix.py --test
py faen_keyfix.py --version
```

## Version 2.1 implementation notes

- Text selection is performed by the C# helper using `SendInput`.
- `Ctrl+C` is sent using the Windows `keybd_event` API.
- `Ctrl+V` is sent using `SendInput`.
- Python continues to handle conversion, settings, the global shortcut, and Windows input-language switching.
- The helper executable is built locally from `FaEnKeyFix.Native.cs` by running the included batch file. Keep it beside the Python application.

## Changelog

### 2.1

- Replaced the previous copy/paste path with a native C# helper to improve compatibility with Windows keyboard simulation.
- Preserved the conversion logic, settings UI, user settings, and features from 2.0.

### 2.0

- Added automatic Caps Lock detection, mapping modes, and a system-tray icon.

## Troubleshooting

- If the log reports a missing native helper, make sure `FaEnKeyFix.Native.exe` is beside `faen_keyfix.py`.
- If helper compilation fails, review the batch-file error and confirm that the .NET Framework 4.x C# compiler is installed.
- Automating elevated windows may require running FaEn KeyFix at the same privilege level.
