# FaEn KeyFix

<p align="center">
  <img src="icon_preview.png" alt="FaEn KeyFix icon" width="128">
</p>

**Fix Persian/English text typed in the wrong keyboard layout on Windows.**

[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-blue)](#requirements)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](#requirements)
[![Version](https://img.shields.io/badge/version-2.0-green)](#changelog)

FaEn KeyFix is a small Windows utility that converts text you typed in the
wrong keyboard layout, pastes the corrected text, and switches the Windows
input language for you. It runs in the background and is triggered by a
global shortcut.

> **Examples**
>
> | You typed | You meant |
> |---|---|
> | `sghl vqh` | سلام رضا |
> | `hSLHK hFD` (Caps Lock on) | آسمان آبی |
> | `sghl 123` | سلام ۱۲۳ |

## Features

- Global hotkey (default `Ctrl+Alt+Space`).
- Bare function keys `F1`–`F24` can be used as the shortcut (`F12` is reserved by Windows).
- Converts the current line prefix (from the start of the line to the caret).
- Automatically switches the Windows input language after conversion.
- **Caps Lock aware**: detects Caps Lock at conversion time and inverts the letter case before mapping.
- Physical mapping verified against the real Windows Persian layout (`00000429`) with `ToUnicodeEx`.
- Settings window: change the shortcut, choose the mapping mode, toggle digit conversion, enable start with Windows, test conversions, read the log, and run self-tests.
- **System tray icon**: minimize the window to hide it in the tray; use the tray menu to reopen the settings or quit.
- Custom application and tray icon (`icon.ico`).
- Offline, no telemetry, no external services.
- Pure Python + tkinter; no compiled components.

## Requirements

- Windows 10 or Windows 11
- Python 3.9 or newer (tested with Python 3.15)
- `tkinter` (included with the standard Python installer)
- [`pyautogui`](https://pypi.org/project/PyAutoGUI/) and [`pyperclip`](https://pypi.org/project/pyperclip/)
- [`pystray`](https://pypi.org/project/pystray/) and [`Pillow`](https://pypi.org/project/Pillow/) (optional; used for the tray and window icon)

## Installation

### Option 1 — one click

1. Download or clone this repository.
2. Run `Run-FaEn-KeyFix.bat`.
   The batch file installs the missing packages and starts the app without
   an extra console window.

### Option 2 — manual

```bat
py -m pip install -r requirements.txt
pyw faen_keyfix.py
```

## Usage

1. Type a phrase in the wrong keyboard layout.
2. Put the caret at the end of the line.
3. Press the shortcut (default `Ctrl+Alt+Space`).

The app selects the text from the beginning of the line to the caret,
converts it, pastes the result, and switches the input language.

Minimizing the window hides it in the system tray. Use the tray icon to
reopen the settings window or quit the app. Closing the window quits the
app.

## Settings window

| Setting | Description |
|---|---|
| **Shortcut** | Press `Change...` and then the new combination. You can use `Ctrl`/`Alt`/`Win` + a key, or a bare function key (`F1`–`F24`, except `F12`). |
| **Mapping mode** | `Auto (detect Caps Lock)` (default), `Physical Shift (Caps Lock off)`, `Caps Lock on (invert case)`, or `Base letters (legacy)`. |
| **Convert digits** | Convert `0-9` ↔ `۰-۹`. |
| **Switch keyboard language automatically** | Change the Windows input language after conversion. |
| **Start with Windows** | Add/remove the app from `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`. |
| **Conversion test** | Type text and see the result immediately. |
| **Log** | Show recent conversions, errors, and language switches. |
| **Self-test** | Run the built-in conversion tests. |

### Mapping modes

- **Auto (detect Caps Lock)** — default. Checks the real Caps Lock state when
  the shortcut is pressed. If Caps Lock is on, English letter case is
  inverted before mapping, so `hSLHK hFD` becomes `آسمان آبی`.
- **Physical Shift (Caps Lock off)** — each physical key keeps its Shift
  state. English `T` becomes the Persian comma, English `S` becomes `ُ`,
  and English `t` becomes `ف`.
- **Caps Lock on (invert case)** — force the inversion. Useful when the
  Caps Lock state changed after typing.
- **Base letters (legacy)** — upper-case English letters map to base Persian
  letters. Kept for compatibility with older behaviour.

## Caps Lock example

When Caps Lock is on, the case of English letters is the opposite of the
Shift state:

```text
You press:   Shift+H  s  l  h  k     Shift+H  f  d
Caps Lock:   on       on on on on    on       on on
You see:     h        S  L  H  K     h        F  D
You meant:   آ        س  م  ا  ن     آ        ب  ی
Result:      آسمان آبی
```

FaEn KeyFix detects this automatically in **Auto** mode.

## Keyboard mapping

The tables are based on the Windows Persian layout (`00000429`), verified
with `ToUnicodeEx`.

| Row | English | Persian |
|---|---|---|
| Top letters | `q w e r t y u i o p` | ض ص ث ق ف غ ع ه خ ح |
| Home letters | `a s d f g h j k l ; '` | ش س ی ب ل ا ت ن م ک گ |
| Bottom letters | `z x c v b n m , .` | ظ ط ز ر ذ د ئ و . |
| Top Shift | `Q W E R T Y U I O P` | ً ٌ ٍ ريال ، ؛ , ] [ |
| Home Shift | `A S D F G H J K L` | َ ُ ِ ّ ۀ آ ـ « » |
| Bottom Shift | `Z X C V B N M` | ة ي ژ ؤ إ أ ء |
| Brackets | `[ ] { }` | ج چ } { |
| Other keys | backslash, backtick, slash, question mark | پ, ÷, /, ؟ |

> **Note:** `Shift+R` in the Windows Persian layout produces the whole word
> `ريال` (with Arabic yeh). The converter handles it as a multi-character key
> in both directions.

## Command line

```bat
py  faen_keyfix.py --test       # run the conversion self-tests
py  faen_keyfix.py --version    # print the version
pyw faen_keyfix.py --minimized  # start minimized (used at login)
```

## Settings file

Settings are stored in:

```text
%APPDATA%\FaEnKeyFix\settings.json
```

They are saved immediately when you change an option and restored on the
next start.

## Building a standalone EXE

The repository includes `FaEnKeyFix.spec` for PyInstaller:

```bat
py -m pip install pyinstaller
pyinstaller FaEnKeyFix.spec
```

The executable is created in `dist\FaEnKeyFix.exe`. The spec already includes
`icon.ico` and the tray-icon hidden imports. Upload the resulting `.exe` to
GitHub Releases instead of committing the `build/` and `dist/` folders.

## Project structure

```text
faen_keyfix.py        main application
requirements.txt      Python dependencies
Run-FaEn-KeyFix.bat   one-click launcher for Windows
README.md             English documentation
README.fa.md          Persian documentation
icon.ico              application / tray icon
icon_preview.png      icon preview for the README
make_icon.py          script that regenerates the icon
FaEnKeyFix.spec       PyInstaller build definition
.gitignore            files excluded from Git
```

## How it works

- `RegisterHotKey` / `GetMessageW` in a daemon thread for the global shortcut.
- `Shift+Home` to select from the line start to the caret.
- `pyperclip` + `pyautogui` for copy/paste and key simulation.
- `ToUnicodeEx` was used to verify the mapping against the real Windows
  Persian layout.
- tkinter for the settings window; no extra GUI dependency.

## Limitations

- Only the current line prefix (line start to caret) is converted.
- Non-text clipboard contents (images, files) cannot be preserved.
- Windows running as administrator cannot be automated unless this app is
  also started as administrator. The global hotkey still fires, but the
  simulated `Ctrl+C` / `Ctrl+V` may be ignored by elevated windows.
- Some exclusive-fullscreen games ignore simulated keyboard input.
- A bare function key (for example `F10`) is captured for the whole desktop,
  so the focused application no longer receives that key.
- Old console windows may not accept `Ctrl+V` for paste; Windows Terminal
  and Notepad work normally.

## Troubleshooting

| Problem | Solution |
|---|---|
| The shortcut does nothing | The shortcut may be used by another program. Open the settings window and choose another one. |
| Nothing happens in an administrator window | Run FaEn KeyFix as administrator, or use a non-elevated window. |
| The shortcut is captured but the text is not converted | Make sure the caret is in a text field and the line contains text. Check the log in the settings window. |
| Caps Lock text is converted incorrectly | Select **Auto (detect Caps Lock)** in the settings window, or the matching fixed mode. |
| `F12` cannot be selected | Windows reserves `F12` for the debugger. |

## Changelog

### 2.0

- Added **Auto (detect Caps Lock)** mode; it is now the default.
- Added **Caps Lock on (invert case)** mode.
- The old physical/base checkbox is now a four-mode selector.
- Existing `settings.json` files with `physical_shift` are migrated automatically.
- Added a system tray icon with **Show settings** and **Quit**.
- Added the FaEn KeyFix application icon.
- 55 self-tests pass.

### 1.9

- Reviewed and corrected the mapping tables against the Windows Persian layout.
- Added identity keys (`.` `:` `"` `|` `<` `>`).
- Kept the physical swaps for `(` `)` and `{` `}`.
- Added backtick/tilde and question-mark mappings.
- `Shift+R` accepts both `ريال` (Arabic yeh) and `ریال` (Persian yeh) on the way back to English.

### 1.8

- Corrected brackets (`[` → ج, `]` → چ), `m` → ئ, and `\` → پ.
- Replaced the Shift row with the real Windows Persian layout.
- Corrected `Shift+Q` (ً), `Shift+R` (ريال), and `Shift+G` (ۀ).
- Derived `PERSIAN_SHIFTED_LOWER` from `SHIFT_PAIRS`.

### 1.7

- Bare function keys (`F1`–`F24`) can be used as the global shortcut.
- `F12` is rejected because Windows reserves it.
- Letters and digits still require `Ctrl`, `Alt`, or `Win`.

### 1.6

- Added the tkinter settings window.
- Physical Shift mapping by default.
- Hotkey can be changed at runtime and is saved.
- Settings are persisted.

### 1.5

- Fixed `,` and `;` conversion.
- Added آ, ژ, Arabic variants, Persian digits, and ٪.
- Mixed-script lines are left untouched.
- Waits for modifier release before `Shift+Home`.
- Clipboard retries, selection cleanup, focused-control language switching, own-window detection, UTF-8 console output.

## Contributing

Issues and pull requests are welcome. Please include:

- Windows version and Python version.
- The exact input text and the expected output.
- The mapping mode (Auto / Physical / Caps Lock / Base).
- Any relevant lines from the log in the settings window.

## License

Add a `LICENSE` file before publishing if you want others to reuse the code.
The MIT License is a common choice for small utilities.

## فارسی

برای توضیحات فارسی، [README.fa.md](README.fa.md) را ببینید.
