# -*- coding: utf-8 -*-
"""
FaEn KeyFix 2.1
Persian <-> English keyboard layout converter for Windows 10 / 11.

Features
--------
* Converts the text from the start of the current line to the caret.
* Switches the Windows input language to match the converted text.
* Small settings window: change the hotkey, toggle mapping options,
  enable start-with-Windows, test conversions and read the log.

Usage
-----
    pyw faen_keyfix.py             # start the settings window (no console)
    py  faen_keyfix.py --test      # run conversion self-tests
    py  faen_keyfix.py --version   # print the version
"""

from __future__ import annotations

import ctypes
import base64
import subprocess
import json
import os
import queue
import string
import sys
import threading
import time
import traceback
import uuid
from ctypes import wintypes

try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:
    pystray = None

try:
    import pyautogui
    import pyperclip
except ImportError as exc:  # pragma: no cover - dependency check
    raise SystemExit(
        f"Missing dependency '{exc.name}'.\n"
        "Install the requirements first:\n"
        "    py -m pip install -r requirements.txt"
    ) from exc

try:
    import tkinter as tk
    from tkinter import messagebox, scrolledtext, ttk
except ImportError:  # pragma: no cover - tkinter is part of normal Python
    tk = None

try:
    import winreg
except ImportError:  # pragma: no cover - Windows only
    winreg = None



VERSION = "2.1"
APP_NAME = "FaEn KeyFix"

def get_resource_path(relative_path):
    """Get absolute path to resource, works for dev and for PyInstaller"""
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)


def create_tray_icon_image():
    icon_path = get_resource_path("icon.ico")
    
    if os.path.exists(icon_path):
        try:
            # باز کردن آیکون و تبدیل به فرمت استاندارد و سایز ۶۴ برای کنار ساعت
            img = Image.open(icon_path)
            img = img.convert("RGBA")
            return img.resize((64, 64), Image.Resampling.LANCZOS)
        except Exception as e:
            print(f"Error loading tray icon: {e}")
            
    # آیکون پیش‌فرض در صورت عدم وجود فایل
    img = Image.new("RGB", (64, 64), color=(30, 30, 30))
    draw = ImageDraw.Draw(img)
    draw.ellipse((4, 4, 60, 60), fill=(0, 120, 200))
    draw.text((18, 18), "FA", fill="white")
    return img



# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

VK_SPACE = 0x20
VK_K = 0x4B
VK_CAPITAL = 0x14
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_LWIN = 0x5B
VK_RWIN = 0x5C

HOTKEY_ID = 1
DEFAULT_HOTKEY = (MOD_CONTROL | MOD_ALT, VK_SPACE)
MODIFIER_VKS = frozenset({0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5})

# Keys that may be used without Ctrl/Alt/Win.  Function keys are safe to
# capture globally; a bare letter or digit would break normal typing.
BARE_KEYS = frozenset(range(0x70, 0x88))  # F1 .. F24

LANG_EN = "00000409"  # English (United States)
LANG_FA = "00000429"  # Persian

DOMINANCE_RATIO = 2  # leave mixed-script lines alone

# pyautogui waits 0.1 s after every call by default; the explicit sleeps
# below are enough and keep the conversion responsive.
pyautogui.PAUSE = 0.03


# ---------------------------------------------------------------------------
# Windows API
# ---------------------------------------------------------------------------

WM_HOTKEY = 0x0312
WM_INPUTLANGCHANGEREQUEST = 0x0050
WM_QUIT = 0x0012
KLF_ACTIVATE = 0x00000100


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("hwndActive", wintypes.HWND),
        ("hwndFocus", wintypes.HWND),
        ("hwndCapture", wintypes.HWND),
        ("hwndMenuOwner", wintypes.HWND),
        ("hwndMoveSize", wintypes.HWND),
        ("hwndCaret", wintypes.HWND),
        ("rcCaret", wintypes.RECT),
    ]


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
user32.UnregisterHotKey.restype = wintypes.BOOL

user32.GetMessageW.argtypes = (
    ctypes.POINTER(wintypes.MSG),
    wintypes.HWND,
    wintypes.UINT,
    wintypes.UINT,
)
user32.GetMessageW.restype = ctypes.c_int

user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_ssize_t)
user32.PostMessageW.restype = wintypes.BOOL
user32.PostThreadMessageW.argtypes = (
    wintypes.DWORD,
    wintypes.UINT,
    wintypes.WPARAM,
    ctypes.c_ssize_t,
)
user32.PostThreadMessageW.restype = wintypes.BOOL

user32.LoadKeyboardLayoutW.argtypes = (wintypes.LPCWSTR, wintypes.UINT)
user32.LoadKeyboardLayoutW.restype = ctypes.c_void_p

user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetGUIThreadInfo.argtypes = (wintypes.DWORD, ctypes.POINTER(GUITHREADINFO))
user32.GetGUIThreadInfo.restype = wintypes.BOOL
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetKeyState.argtypes = (ctypes.c_int,)
user32.GetKeyState.restype = ctypes.c_short

user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.GetKeyNameTextW.argtypes = (wintypes.LONG, wintypes.LPWSTR, ctypes.c_int)
user32.GetKeyNameTextW.restype = ctypes.c_int

kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.GetConsoleWindow.restype = wintypes.HWND

busy = threading.Lock()
LOG_QUEUE: "queue.Queue[str]" = queue.Queue()


# ---------------------------------------------------------------------------
# Keyboard layout tables (Windows "Persian" 00000429, verified with ToUnicodeEx)
# ---------------------------------------------------------------------------

# (English key, Persian character) for the unshifted state of each physical key.
KEY_PAIRS = (
    ("q", "ض"), ("w", "ص"), ("e", "ث"), ("r", "ق"), ("t", "ف"),
    ("y", "غ"), ("u", "ع"), ("i", "ه"), ("o", "خ"), ("p", "ح"),
    ("[", "ج"), ("]", "چ"), ("\\", "پ"),
    ("a", "ش"), ("s", "س"), ("d", "ی"), ("f", "ب"), ("g", "ل"),
    ("h", "ا"), ("j", "ت"), ("k", "ن"), ("l", "م"), (";", "ک"),
    ("'", "گ"), ("`", "÷"),
    ("z", "ظ"), ("x", "ط"), ("c", "ز"), ("v", "ر"), ("b", "ذ"),
    ("n", "د"), ("m", "ئ"), (",", "و"), (".", "."),
)

# (English Shift+key, Persian Shift+key): the physical shifted layout.
# Example: English "T" is the same key as Persian "،" (Shift+t).
SHIFT_PAIRS = (
    ("Q", "ً"), ("W", "ٌ"), ("E", "ٍ"),
    ("R", "\u0631\u064a\u0627\u0644"),  # Shift+R types "ريال" (Arabic yeh)
    ("T", "،"), ("Y", "؛"), ("U", ","), ("I", "]"), ("O", "["),
    ("P", "\\"),
    ("A", "َ"), ("S", "ُ"), ("D", "ِ"), ("F", "ّ"), ("G", "ۀ"),
    ("H", "آ"), ("J", "ـ"), ("K", "«"), ("L", "»"),
    ("Z", "ة"), ("X", "ي"), ("V", "ؤ"), ("B", "إ"), ("N", "أ"),
    ("M", "ء"), ("C", "ژ"),
    # The Persian layout swaps ( ) and { } on these physical keys.
    ("(", ")"), (")", "("), ("{", "}"), ("}", "{"),
    # These keys produce the same character in both layouts.
    (":", ":"), ('"', '"'), ("|", "|"), ("<", "<"), (">", ">"),
    ("~", "×"), ("?", "؟"),
)

# Shift+R emits a four-character word, which str.translate cannot map as a
# single key.  The reverse direction is handled in Converter.convert().
# Windows emits it with Arabic yeh (U+064A); the Persian-yeh spelling
# (U+06CC) is accepted as well.  Values are (physical mode, Caps Lock mode).
FA_MULTI_TO_EN = {
    "\u0631\u064a\u0627\u0644": ("R", "r"),
    "\u0631\u06cc\u0627\u0644": ("R", "r"),
}

# Case-insensitive fallback (useful when Persian was typed with Caps Lock on).
# Derived from SHIFT_PAIRS so it cannot drift out of sync.  Punctuation is
# excluded; Persian punctuation is handled by PERSIAN_PUNCTUATION below.
PERSIAN_SHIFTED_LOWER = {
    fa: en.lower()
    for en, fa in SHIFT_PAIRS
    if len(fa) == 1 and fa not in string.punctuation and fa not in "،؛"
}

# Persian punctuation -> the English punctuation users usually mean.
# These are readability mappings; a physical mapping in SHIFT_PAIRS wins.
PERSIAN_PUNCTUATION = {"؟": "?", "،": ",", "؛": ";", "٪": "%"}

PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
ENGLISH_DIGITS = "0123456789"

PERSIAN_LETTERS = frozenset(
    "اآأإءؤئبپتثجچحخدذرزژسشصضطظعغفقکگلمنوهیةيكۀـ"
    "ًٌٍَُِّْٰٓٔ"
)
LATIN_LETTERS = frozenset(string.ascii_letters)

MODE_AUTO = "auto"
MODE_PHYSICAL = "physical"
MODE_CAPSLOCK = "capslock"
MODE_BASE = "base"
MAPPING_MODES = (MODE_AUTO, MODE_PHYSICAL, MODE_CAPSLOCK, MODE_BASE)
MODE_LABELS = {
    MODE_AUTO: "Auto (detect Caps Lock)",
    MODE_PHYSICAL: "Physical Shift (Caps Lock off)",
    MODE_CAPSLOCK: "Caps Lock on (invert case)",
    MODE_BASE: "Base letters (legacy)",
}


def caps_lock_on():
    """Return True when the Caps Lock toggle is currently on."""

    return bool(user32.GetKeyState(VK_CAPITAL) & 0x0001)


def build_tables(mapping_mode=MODE_PHYSICAL, convert_digits=True):
    """Build the two translation tables without value collisions."""

    en_to_fa = dict(KEY_PAIRS)
    fa_to_en = {fa: en for en, fa in KEY_PAIRS}

    if mapping_mode in (MODE_AUTO, MODE_PHYSICAL, MODE_CAPSLOCK):
        # Readability punctuation first: physical keys override it.
        fa_to_en.update(PERSIAN_PUNCTUATION)
        for en, fa in SHIFT_PAIRS:
            en_to_fa[en] = fa
            if len(fa) == 1:
                fa_to_en[fa] = en
    else:
        # Base-letter fallback (legacy): upper-case letters -> base Persian.
        en_to_fa.update({en.upper(): fa for en, fa in KEY_PAIRS if en.isalpha()})
        fa_to_en.update(PERSIAN_SHIFTED_LOWER)
        fa_to_en.update(PERSIAN_PUNCTUATION)

    if convert_digits:
        en_to_fa.update(zip(ENGLISH_DIGITS, PERSIAN_DIGITS))
        fa_to_en.update(zip(PERSIAN_DIGITS, ENGLISH_DIGITS))

    return str.maketrans(en_to_fa), str.maketrans(fa_to_en)


class Converter:
    def __init__(self, mapping_mode=MODE_PHYSICAL, convert_digits=True):
        self.mapping_mode = mapping_mode
        self.convert_digits = convert_digits
        self.en_to_fa = None
        self.fa_to_en = None
        self.rebuild()

    def rebuild(self):
        self.en_to_fa, self.fa_to_en = build_tables(
            self.mapping_mode,
            self.convert_digits,
        )

    def configure(self, mapping_mode=None, convert_digits=None):
        changed = False

        if mapping_mode is not None and mapping_mode != self.mapping_mode:
            self.mapping_mode = mapping_mode
            changed = True

        if convert_digits is not None and convert_digits != self.convert_digits:
            self.convert_digits = convert_digits
            changed = True

        if changed:
            self.rebuild()

    def detect_target(self, text):
        """Return "fa" or "en" (the intended language) or None if unclear."""

        fa_count = sum(ch in PERSIAN_LETTERS for ch in text)
        en_count = sum(ch in LATIN_LETTERS for ch in text)

        if fa_count > en_count and fa_count >= DOMINANCE_RATIO * en_count:
            return "en"  # Persian characters were typed -> English was meant

        if en_count > fa_count and en_count >= DOMINANCE_RATIO * fa_count:
            return "fa"  # Latin characters were typed -> Persian was meant

        return None

    def convert(self, text, caps_lock=None):
        """Return (converted_text, target_language) or (None, None)."""

        target = self.detect_target(text)

        if target is None:
            return None, None

        if target == "fa":
            if caps_lock is None:
                caps_lock = caps_lock_on()

            if self.mapping_mode == MODE_CAPSLOCK or (
                self.mapping_mode == MODE_AUTO and caps_lock
            ):
                # With Caps Lock on, the English letter case is inverted
                # relative to the Shift state.  Undo that before mapping.
                text = text.swapcase()
            table = self.en_to_fa
        else:
            for fa, (physical, base) in FA_MULTI_TO_EN.items():
                text = text.replace(
                    fa,
                    base if self.mapping_mode == MODE_BASE else physical,
                )
            table = self.fa_to_en

        return text.translate(table), target


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

def settings_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, "FaEnKeyFix")


def settings_path():
    return os.path.join(settings_dir(), "settings.json")


class Settings:
    def __init__(self):
        self.hotkey_mods, self.hotkey_vk = DEFAULT_HOTKEY
        self.mapping_mode = MODE_AUTO
        self.convert_digits = True
        self.switch_layout = True

    def load(self):
        try:
            with open(settings_path(), encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return

        mods = data.get("hotkey_mods")
        vk = data.get("hotkey_vk")

        if (
            isinstance(mods, int)
            and isinstance(vk, int)
            and 1 <= vk <= 255
            and (mods & (MOD_CONTROL | MOD_ALT | MOD_WIN) or vk in BARE_KEYS)
        ):
            self.hotkey_mods = mods & (MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_WIN)
            self.hotkey_vk = vk

        mode = data.get("mapping_mode")
        if mode in MAPPING_MODES:
            self.mapping_mode = mode
        else:
            # Migrate settings written by 1.9 and older.
            physical = data.get("physical_shift")
            if isinstance(physical, bool):
                # 1.9 and older had no Caps Lock mode; turn the old default
                # into auto-detect so Caps Lock typing starts working.
                self.mapping_mode = MODE_AUTO if physical else MODE_BASE

        for name in ("convert_digits", "switch_layout"):
            value = data.get(name)
            if isinstance(value, bool):
                setattr(self, name, value)

    def save(self):
        data = {
            "hotkey_mods": self.hotkey_mods,
            "hotkey_vk": self.hotkey_vk,
            "mapping_mode": self.mapping_mode,
            "convert_digits": self.convert_digits,
            "switch_layout": self.switch_layout,
        }

        try:
            os.makedirs(settings_dir(), exist_ok=True)
            temporary = settings_path() + ".tmp"
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
            os.replace(temporary, settings_path())
        except OSError as exc:
            log("SETTINGS-ERROR", str(exc))


SETTINGS = Settings()
CONVERTER = Converter(SETTINGS.mapping_mode, SETTINGS.convert_digits)


# ---------------------------------------------------------------------------
# Start with Windows
# ---------------------------------------------------------------------------

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_NAME = "FaEnKeyFix"


def autostart_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'

    executable = sys.executable
    pythonw = os.path.join(os.path.dirname(executable), "pythonw.exe")

    if os.path.isfile(pythonw):
        executable = pythonw

    return f'"{executable}" "{os.path.abspath(__file__)}" --minimized'


def autostart_enabled():
    if winreg is None:
        return False

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, AUTOSTART_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled):
    if winreg is None:
        return False

    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            if enabled:
                winreg.SetValueEx(
                    key,
                    AUTOSTART_NAME,
                    0,
                    winreg.REG_SZ,
                    autostart_command(),
                )
            else:
                try:
                    winreg.DeleteValue(key, AUTOSTART_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError as exc:
        log("AUTOSTART-ERROR", str(exc))
        return False


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def log(tag, message=""):
    line = f"{time.strftime('%H:%M:%S')} [{tag}] {message}"
    LOG_QUEUE.put(line)

    if sys.stdout is not None:
        try:
            print(line, flush=True)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Clipboard helpers
# ---------------------------------------------------------------------------

def read_clipboard(retries=5):
    for attempt in range(retries):
        try:
            return pyperclip.paste()
        except Exception:
            if attempt + 1 < retries:
                time.sleep(0.05)
    return None


def write_clipboard(text, retries=5):
    for attempt in range(retries):
        try:
            pyperclip.copy(text)
            return True
        except Exception:
            if attempt + 1 < retries:
                time.sleep(0.05)
    return False


def native_helper_path():
    """Return the compiled .NET Framework helper beside this script or app."""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "FaEnKeyFix.Native.exe")


def run_native_helper(*args, timeout=5.0):
    """Run the native Windows keyboard/clipboard bridge."""
    helper = native_helper_path()
    if not os.path.isfile(helper):
        log("NATIVE-HELPER-MISSING", helper)
        return None

    try:
        result = subprocess.run(
            [helper, *args],
            capture_output=True,
            text=True,
            encoding="ascii",
            errors="replace",
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except Exception as exc:
        log("NATIVE-HELPER-ERROR", str(exc))
        return None

    output = (result.stdout or "").strip()
    if output.startswith("OK:"):
        try:
            return base64.b64decode(output[3:]).decode("utf-8")
        except Exception as exc:
            log("NATIVE-HELPER-DECODE-ERROR", str(exc))
            return None

    if output.startswith("ERR:"):
        try:
            detail = base64.b64decode(output[4:]).decode("utf-8", errors="replace")
        except Exception:
            detail = output
        log("NATIVE-HELPER-FAILED", f"exit={result.returncode}; {detail}")
    else:
        stderr = (result.stderr or "").strip()
        log(
            "NATIVE-HELPER-FAILED",
            f"exit={result.returncode}; output={output!r}; stderr={stderr!r}",
        )
    return None


def copy_selected_text(timeout=1.8):
    """Select to line start and copy through the proven .NET/keybd_event bridge."""
    # A short pause lets the target application finish processing Shift+Home.
    return run_native_helper(
        "capture", str(int(timeout * 1000)), "150", timeout=timeout + 3.0
    )


def paste_converted_text(text):
    """Set Unicode clipboard text and paste it through the .NET bridge."""
    encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
    return run_native_helper("paste", encoded, timeout=5.0) == "PASTE_SENT"


# ---------------------------------------------------------------------------
# Keyboard helpers
# ---------------------------------------------------------------------------

def select_to_line_start():
    """Select from the beginning of the line to the caret (Shift+Home)."""

    pyautogui.keyDown("shift")
    try:
        pyautogui.press("home")
    finally:
        pyautogui.keyUp("shift")


def collapse_selection():
    """Collapse a selection back to the caret without changing the text."""

    try:
        pyautogui.press("right")
    except Exception:
        pass


def wait_for_modifiers_released(timeout=2.0):
    """Wait for Ctrl/Alt to be released so Shift+Home is not Ctrl+Shift+Home."""

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        ctrl_down = user32.GetAsyncKeyState(VK_CONTROL) & 0x8000
        alt_down = user32.GetAsyncKeyState(VK_MENU) & 0x8000
        if not ctrl_down and not alt_down:
            return True
        time.sleep(0.01)

    return False


def foreground_is_self():
    """True when our own window or console has the focus."""

    foreground = user32.GetForegroundWindow()
    if not foreground:
        return False

    console = kernel32.GetConsoleWindow()
    if console and foreground == console:
        return True

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(foreground, ctypes.byref(pid))
    return pid.value == os.getpid()


def current_modifiers():
    modifiers = 0

    if user32.GetAsyncKeyState(VK_CONTROL) & 0x8000:
        modifiers |= MOD_CONTROL
    if user32.GetAsyncKeyState(VK_MENU) & 0x8000:
        modifiers |= MOD_ALT
    if user32.GetAsyncKeyState(VK_SHIFT) & 0x8000:
        modifiers |= MOD_SHIFT
    if (
        user32.GetAsyncKeyState(VK_LWIN) & 0x8000
        or user32.GetAsyncKeyState(VK_RWIN) & 0x8000
    ):
        modifiers |= MOD_WIN

    return modifiers


def key_name(vk):
    scan_code = user32.MapVirtualKeyW(vk, 0)
    buffer = ctypes.create_unicode_buffer(64)

    if user32.GetKeyNameTextW(scan_code << 16, buffer, len(buffer)):
        return buffer.value

    if 0x30 <= vk <= 0x5A:
        return chr(vk)

    return f"VK{vk:02X}"


def hotkey_text(modifiers, vk):
    parts = []

    if modifiers & MOD_CONTROL:
        parts.append("Ctrl")
    if modifiers & MOD_ALT:
        parts.append("Alt")
    if modifiers & MOD_SHIFT:
        parts.append("Shift")
    if modifiers & MOD_WIN:
        parts.append("Win")

    parts.append(key_name(vk))
    return "+".join(parts)


# ---------------------------------------------------------------------------
# Input language switching
# ---------------------------------------------------------------------------

def _focused_window():
    """Return the focused control, which is the most reliable target."""

    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None

    thread_id = user32.GetWindowThreadProcessId(hwnd, None)

    if thread_id:
        info = GUITHREADINFO()
        info.cbSize = ctypes.sizeof(GUITHREADINFO)
        if user32.GetGUIThreadInfo(thread_id, ctypes.byref(info)) and info.hwndFocus:
            return info.hwndFocus

    return hwnd


def switch_keyboard_layout(layout_id):
    """Change the input language of the foreground application."""

    hkl = user32.LoadKeyboardLayoutW(layout_id, KLF_ACTIVATE)

    if not hkl:
        log("LANGUAGE-ERROR", f"cannot load layout {layout_id}")
        return False

    # Post to both the focused control and the top-level window: most
    # applications handle one of the two, and the duplicate is harmless.
    targets = []
    for hwnd in (_focused_window(), user32.GetForegroundWindow()):
        if hwnd and hwnd not in targets:
            targets.append(hwnd)

    if not targets:
        log("LANGUAGE-ERROR", "no foreground window")
        return False

    results = [
        user32.PostMessageW(hwnd, WM_INPUTLANGCHANGEREQUEST, 0, hkl)
        for hwnd in targets
    ]

    if any(results):
        log("LANGUAGE", f"switched to {layout_id}")
        return True

    log("LANGUAGE-ERROR", "Windows rejected the language change")
    return False


# ---------------------------------------------------------------------------
# Main conversion process
# ---------------------------------------------------------------------------

def request_conversion():
    log("HOTKEY", "shortcut received")
    threading.Thread(target=convert_current_line, daemon=True).start()


def convert_current_line():
    if not busy.acquire(blocking=False):
        log("BUSY", "previous conversion is still running")
        return

    old_clipboard = None
    clipboard_saved = False

    try:
        if foreground_is_self():
            log("SKIP", "the FaEn KeyFix window is focused")
            return

        if not wait_for_modifiers_released():
            log("KEYS-HELD", "release Ctrl/Alt and try again")
            return

        old_clipboard = read_clipboard()
        clipboard_saved = old_clipboard is not None

        selected = copy_selected_text()

        if selected is None:
            log("COPY-FAILED", "the selected text could not be copied")
            collapse_selection()
            return

        if not selected.strip():
            log("EMPTY", "nothing to convert")
            collapse_selection()
            return

        log("COPIED", repr(selected))

        converted, target = CONVERTER.convert(selected)

        if converted is None:
            log("LANG-UNKNOWN", "cannot detect the text language")
            collapse_selection()
            return

        if converted == selected:
            log("UNCHANGED", "the text did not change")
            collapse_selection()
            return

        if not paste_converted_text(converted):
            log("PASTE-FAILED", "the .NET helper could not paste converted text")
            collapse_selection()
            return
        time.sleep(0.25)

        if SETTINGS.switch_layout:
            layout = LANG_FA if target == "fa" else LANG_EN
            switch_keyboard_layout(layout)

        log("OK", f"{selected!r} -> {converted!r}")

    except Exception:
        log("ERROR", "conversion failed")
        traceback.print_exc()

    finally:
        if clipboard_saved:
            time.sleep(0.30)
            if not write_clipboard(old_clipboard):
                log("CLIPBOARD-WARN", "could not restore the previous clipboard")

        busy.release()


# ---------------------------------------------------------------------------
# Global hotkey listener
# ---------------------------------------------------------------------------

class HotkeyListener(threading.Thread):
    def __init__(self, modifiers, vk, callback):
        super().__init__(daemon=True, name="FaEnHotkey")
        self.modifiers = modifiers | MOD_NOREPEAT
        self.vk = vk
        self.callback = callback
        self.thread_id = None
        self.ready = threading.Event()
        self.registered = False

    def run(self):
        self.thread_id = kernel32.GetCurrentThreadId()
        self.registered = bool(
            user32.RegisterHotKey(None, HOTKEY_ID, self.modifiers, self.vk)
        )
        self.ready.set()

        if not self.registered:
            return

        message = wintypes.MSG()

        try:
            while True:
                result = user32.GetMessageW(ctypes.byref(message), None, 0, 0)
                if result <= 0:
                    break
                if message.message == WM_HOTKEY and message.wParam == HOTKEY_ID:
                    self.callback()
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)

    def stop(self):
        if self.thread_id:
            user32.PostThreadMessageW(self.thread_id, WM_QUIT, 0, 0)
        self.join(1.0)


# ---------------------------------------------------------------------------
# GUI
# ---------------------------------------------------------------------------

_ToplevelBase = tk.Toplevel if tk is not None else object


class HotkeyCaptureDialog(_ToplevelBase):
    def __init__(self, parent, current):
        super().__init__(parent)
        self.result = None

        self.title("Change shortcut")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        frame = ttk.Frame(self, padding=18)
        frame.pack(fill="both", expand=True)

        ttk.Label(
            frame,
            text="Press the new shortcut",
            font=("Segoe UI", 12, "bold"),
        ).pack()
        ttk.Label(
            frame,
            text="Hold Ctrl, Alt or Win and press a key.\n"
                 "You can also press F1-F12 alone, but it will\n"
                 "override that key in every application.\n"
                 "Press Esc to cancel.",
            justify="center",
        ).pack(pady=(6, 12))

        self.preview = tk.StringVar(value=hotkey_text(*current))
        ttk.Label(
            frame,
            textvariable=self.preview,
            font=("Segoe UI", 14),
        ).pack(pady=(0, 12))

        ttk.Button(frame, text="Cancel", command=self.destroy).pack()

        self.bind("<KeyPress>", self._on_key)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.after(80, self._grab_focus)
        self.wait_window(self)

    def _grab_focus(self):
        self.lift()
        self.focus_force()



    def _on_key(self, event):
        vk = event.keycode

        if vk == 0x1B:  # Esc
            self.destroy()
            return "break"

        if vk in MODIFIER_VKS:
            return "break"

        if vk == 0x7B:  # F12 is reserved by the Windows debugger
            self.preview.set("F12 is reserved by Windows")
            return "break"

        modifiers = current_modifiers()

        if (
            not modifiers & (MOD_CONTROL | MOD_ALT | MOD_WIN)
            and vk not in BARE_KEYS
        ):
            self.preview.set("Add Ctrl, Alt or Win (or use F1-F12)")
            return "break"

        if not vk:
            self.preview.set("Unsupported key")
            return "break"

        self.result = (modifiers, vk)
        self.destroy()
        return "break"


class App:
    def __init__(self, root, start_minimized=False):
        self.root = root
        self.listener = None

        root.title(f"{APP_NAME} {VERSION}")

        # --- بخش جدید برای آیکون پنجره ---
        
        icon_path = get_resource_path("icon.ico")
        if os.path.exists(icon_path):
            try:
                # استفاده از Pillow برای خواندن و تبدیل به سایز مناسب
                from PIL import ImageTk
                img = Image.open(icon_path).resize((32, 32), Image.Resampling.LANCZOS)
                self.window_icon = ImageTk.PhotoImage(img) # باید در self ذخیره شود تا حذف نشود
                root.iconphoto(True, self.window_icon)
            except Exception as e:
                print(f"Could not load window icon: {e}")
        icon_path = get_resource_path("icon.ico")
        
        root.resizable(False, False)

        self.hotkey_var = tk.StringVar(
            value=hotkey_text(SETTINGS.hotkey_mods, SETTINGS.hotkey_vk)
        )
        self.status_var = tk.StringVar(value="Starting...")
        self.mode_var = tk.StringVar(value=SETTINGS.mapping_mode)
        self.digits_var = tk.BooleanVar(value=SETTINGS.convert_digits)
        self.layout_var = tk.BooleanVar(value=SETTINGS.switch_layout)
        self.autostart_var = tk.BooleanVar(value=autostart_enabled())
        self.test_input = tk.StringVar()
        self.test_output = tk.StringVar(value="")

        self._build_ui()
        self._setup_tray()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind("<Unmap>", self._on_unmap)
        root.after(150, self._poll_log)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(150, self._poll_log)

        registered = self._start_listener()

        if not registered and not start_minimized:
            root.after(250, self._warn_shortcut)

        if start_minimized:
            root.after(0, root.iconify)
    

    def _show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _toggle_enabled(self):
        # اگر می‌خواهید امکان غیرفعال کردن موقت را داشته باشید
        if self.listener is not None:
            self._stop_listener()
            self.status_var.set("Disabled")
        else:
            self._start_listener()
            
    def _warn_shortcut(self):
        if self.root.winfo_exists():
            messagebox.showwarning(
                APP_NAME,
                "The shortcut is already in use.\n"
                "Choose another one with the Change button.",
            )
    def _setup_tray(self):
        if pystray is None:
            log("TRAY", "pystray not installed; tray icon disabled")
            return

        image = create_tray_icon_image()

        menu = pystray.Menu(
            pystray.MenuItem(
                "Show settings",
                lambda icon, item: self.root.after(0, self._show_window),
                default=True,
            ),
            pystray.MenuItem(
                "Quit",
                lambda icon, item: self.root.after(0, self.on_close),
            ),
        )


        self.tray_icon = pystray.Icon(
            "FaEnKeyFix",
            image,
            title=f"{APP_NAME} {VERSION}",
            menu=menu,
        )

        # pystray در یک thread جداگانه اجرا می‌شود
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _on_unmap(self, event):
        if self.root.state() == "iconic":
            self.root.withdraw()
            return
        # گاهی state هنوز به‌روز نشده؛ دوباره چک می‌کنیم
        self.root.after(50, self._check_minimized)
    def _check_minimized(self):
        try:
            if self.root.state() == "iconic":
                self.root.withdraw()
        except tk.TclError:
            pass

            

    # -- UI ---------------------------------------------------------------

    def _build_ui(self):
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.columnconfigure(1, weight=0)

        ttk.Label(
            outer,
            text=APP_NAME,
            font=("Segoe UI", 15, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            outer,
            text=f"Version {VERSION}",
            foreground="#666666",
        ).grid(row=0, column=1, sticky="e")

        hotkey_frame = ttk.LabelFrame(outer, text="Shortcut", padding=10)
        hotkey_frame.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 6))
        hotkey_frame.columnconfigure(0, weight=1)

        ttk.Label(
            hotkey_frame,
            textvariable=self.hotkey_var,
            font=("Segoe UI", 12),
        ).grid(row=0, column=0, sticky="w")
        ttk.Button(
            hotkey_frame,
            text="Change...",
            command=self.change_hotkey,
        ).grid(row=0, column=1, padx=(10, 0))

        ttk.Label(
            hotkey_frame,
            text="Function keys such as F10 can be used alone (global).",
            foreground="#666666",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))

        options = ttk.LabelFrame(outer, text="Options", padding=10)
        options.grid(row=2, column=0, columnspan=2, sticky="ew", pady=6)

        ttk.Label(
            options,
            text="Mapping mode:",
        ).grid(row=0, column=0, sticky="w")

        mode_frame = ttk.Frame(options)
        mode_frame.grid(row=1, column=0, sticky="w", padx=(12, 0))

        for mode in MAPPING_MODES:
            ttk.Radiobutton(
                mode_frame,
                text=MODE_LABELS[mode],
                value=mode,
                variable=self.mode_var,
                command=self._apply_options,
            ).pack(anchor="w")

        ttk.Label(
            options,
            text='Use "Auto" to detect Caps Lock, or pick a fixed mode.',
            foreground="#666666",
        ).grid(row=2, column=0, sticky="w", pady=(4, 0))

        ttk.Checkbutton(
            options,
            text="Convert digits (0-9 <-> ۰-۹)",
            variable=self.digits_var,
            command=self._apply_options,
        ).grid(row=3, column=0, sticky="w", pady=(6, 0))

        ttk.Checkbutton(
            options,
            text="Switch keyboard language automatically",
            variable=self.layout_var,
            command=self._apply_options,
        ).grid(row=4, column=0, sticky="w")

        ttk.Checkbutton(
            options,
            text="Start with Windows",
            variable=self.autostart_var,
            command=self._toggle_autostart,
        ).grid(row=5, column=0, sticky="w", pady=(6, 0))

        test_frame = ttk.LabelFrame(outer, text="Conversion test", padding=10)
        test_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=6)
        test_frame.columnconfigure(0, weight=1)

        test_entry = ttk.Entry(test_frame, textvariable=self.test_input)
        test_entry.grid(row=0, column=0, sticky="ew")
        test_entry.bind("<Return>", lambda event: self.run_test())

        ttk.Button(
            test_frame,
            text="Convert",
            command=self.run_test,
        ).grid(row=0, column=1, padx=(8, 0))

        ttk.Label(
            test_frame,
            textvariable=self.test_output,
            wraplength=470,
            justify="left",
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

        log_frame = ttk.LabelFrame(outer, text="Log", padding=6)
        log_frame.grid(row=4, column=0, columnspan=2, sticky="ew", pady=6)

        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=7,
            width=64,
            state="disabled",
            wrap="word",
            font=("Segoe UI", 9),
        )
        self.log_text.pack(fill="both", expand=True)

        buttons = ttk.Frame(outer)
        buttons.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(8, 0))

        ttk.Label(buttons, textvariable=self.status_var).pack(side="left")
        ttk.Button(
            buttons,
            text="Quit",
            command=self.on_close,
        ).pack(side="right")
        ttk.Button(
            buttons,
            text="Self-test",
            command=self.show_self_test,
        ).pack(side="right", padx=(0, 6))

    # -- listener ---------------------------------------------------------

    def _start_listener(self, modifiers=None, vk=None):
        self._stop_listener()

        modifiers = SETTINGS.hotkey_mods if modifiers is None else modifiers
        vk = SETTINGS.hotkey_vk if vk is None else vk

        listener = HotkeyListener(modifiers, vk, request_conversion)
        listener.start()
        listener.ready.wait(2.0)

        if not listener.registered:
            self.status_var.set("Shortcut unavailable - change it")
            log("REGISTER-FAILED", f"{hotkey_text(modifiers, vk)} is already in use")
            return False

        self.listener = listener
        self.hotkey_var.set(hotkey_text(modifiers, vk))
        self.status_var.set(f"Listening: {hotkey_text(modifiers, vk)}")
        log("READY", f"shortcut {hotkey_text(modifiers, vk)} registered")
        return True

    def _stop_listener(self):
        if self.listener is not None:
            self.listener.stop()
            self.listener = None

    def change_hotkey(self):
        old = (SETTINGS.hotkey_mods, SETTINGS.hotkey_vk)

        # Free the current hotkey so the dialog can capture every key.
        self._stop_listener()
        combo = HotkeyCaptureDialog(self.root, old).result

        if combo is None or combo == old:
            self._start_listener(*old)
            return

        if self._start_listener(*combo):
            SETTINGS.hotkey_mods, SETTINGS.hotkey_vk = combo
            SETTINGS.save()
        else:
            messagebox.showerror(
                APP_NAME,
                "That shortcut is already used by another program.",
            )
            self._start_listener(*old)

    # -- options ----------------------------------------------------------

    def _apply_options(self):
        SETTINGS.mapping_mode = self.mode_var.get()
        SETTINGS.convert_digits = bool(self.digits_var.get())
        SETTINGS.switch_layout = bool(self.layout_var.get())
        CONVERTER.configure(SETTINGS.mapping_mode, SETTINGS.convert_digits)
        SETTINGS.save()

    def _toggle_autostart(self):
        enabled = bool(self.autostart_var.get())

        if set_autostart(enabled):
            log("AUTOSTART", "enabled" if enabled else "disabled")
        else:
            self.autostart_var.set(not enabled)
            messagebox.showerror(
                APP_NAME,
                "Could not update the Windows startup entry.",
            )

    # -- conversion test --------------------------------------------------

    def run_test(self):
        text = self.test_input.get()

        if not text:
            self.test_output.set("Type something first.")
            return

        converted, target = CONVERTER.convert(text)

        if converted is None:
            self.test_output.set("Language not detected (mixed or no letters).")
        elif target == "fa":
            self.test_output.set(f"Persian: {converted}")
        else:
            self.test_output.set(f"English: {converted}")

    def show_self_test(self):
        failures, lines = run_self_tests()

        window = tk.Toplevel(self.root)
        window.title("Self-test")
        window.geometry("680x420")
        window.transient(self.root)

        text = scrolledtext.ScrolledText(
            window,
            wrap="word",
            font=("Segoe UI", 9),
        )
        text.pack(fill="both", expand=True)
        text.insert("1.0", "\n".join(lines))
        text.configure(state="disabled")

        ttk.Button(window, text="Close", command=window.destroy).pack(pady=8)

        if failures:
            self.status_var.set(f"Self-test: {failures} failure(s)")
        else:
            self.status_var.set("Self-test: all passed")

    # -- logging ----------------------------------------------------------

    def _poll_log(self):
        try:
            while True:
                self._append_log(LOG_QUEUE.get_nowait())
        except queue.Empty:
            pass

        if self.root.winfo_exists():
            self.root.after(150, self._poll_log)

    def _append_log(self, line):
        widget = self.log_text
        widget.configure(state="normal")
        widget.insert("end", line + "\n")

        if int(widget.index("end-1c").split(".")[0]) > 400:
            widget.delete("1.0", "101.0")

        widget.see("end")
        widget.configure(state="disabled")

    # -- shutdown ---------------------------------------------------------

    def shutdown(self):
        self._stop_listener()
        if getattr(self, "tray_icon", None):
            try:
                self.tray_icon.stop()
            except Exception:
                pass
            SETTINGS.save()

    def on_close(self):
        self.shutdown()
        self.root.destroy()


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

def run_self_tests():
    physical = Converter(MODE_PHYSICAL, convert_digits=True)
    capslock = Converter(MODE_CAPSLOCK, convert_digits=True)
    base = Converter(MODE_BASE, convert_digits=True)
    auto = Converter(MODE_AUTO, convert_digits=True)

    cases = (
        ("physical", physical, "sghl", "سلام"),
        ("physical", physical, "hello", "اثممخ"),
        ("physical", physical, "HELLO", "آٍ»»["),
        ("physical", physical, "T", "،"),
        ("physical", physical, "S", "ُ"),
        ("physical", physical, "ُ", "S"),
        ("physical", physical, "qwerty", "ضصثقفغ"),
        ("physical", physical, "sghl;ls", "سلامکمس"),
        ("physical", physical, "sghl,j", "سلاموت"),
        ("physical", physical, "sghl 123", "سلام ۱۲۳"),
        ("physical", physical, "sghl?", "سلام؟"),
        ("physical", physical, "سلام", "sghl"),
        ("physical", physical, "ژاله", "Chgi"),
        ("physical", physical, "آب", "Hf"),
        ("physical", physical, "سلام ۱۲۳", "sghl 123"),
        ("physical", physical, "سلام؟", "sghl?"),
        ("physical", physical, "سلام hello", None),
        ("physical", physical, "m", "ئ"),
        ("physical", physical, "ئ", "m"),
        ("physical", physical, "s[", "سج"),
        ("physical", physical, "سج", "s["),
        ("physical", physical, "s]", "سچ"),
        ("physical", physical, "سچ", "s]"),
        ("physical", physical, "p\\", "حپ"),
        ("physical", physical, "حپ", "p\\"),
        ("physical", physical, "R", "ريال"),
        ("physical", physical, "ريال", "R"),
        ("physical", physical, "\u0631\u06cc\u0627\u0644", "R"),
        ("physical", physical, "G", "ۀ"),
        ("physical", physical, "ۀ", "G"),
        ("physical", physical, "سلام،", "sghlT"),
        ("physical", physical, "sghlT", "سلام،"),
        ("physical", physical, "s(", "س)"),
        ("physical", physical, "س)", "s("),
        ("physical", physical, "s{", "س}"),
        ("physical", physical, "س}", "s{"),
        ("physical", physical, "s`", "س÷"),
        ("physical", physical, "س÷", "s`"),
        ("physical", physical, "s~", "س×"),
        ("physical", physical, "س×", "s~"),
        ("base", base, "HELLO", "اثممخ"),
        ("base", base, "سلام", "sghl"),
        ("base", base, "آب", "hf"),
        ("capslock", capslock, "SGHL", "سلام"),
        ("capslock", capslock, "VQH", "رضا"),
        ("capslock", capslock, "hSLHK", "آسمان"),
        ("capslock", capslock, "hFD", "آبی"),
        ("capslock", capslock, "hSLHK hFD", "آسمان آبی"),
        ("capslock", capslock, "hSLHK hFD!", "آسمان آبی!"),
        ("capslock", capslock, "hSLHK 123", "آسمان ۱۲۳"),
        ("capslock", capslock, "سلام", "sghl"),
        ("capslock", capslock, "آسمان آبی", "Hslhk Hfd"),
        ("auto", auto, "hSLHK hFD", "آسمان آبی", True),
        ("auto", auto, "SGHL", "سلام", True),
        ("auto", auto, "sghl", "سلام", False),
    )

    failures = 0
    lines = []

    for case in cases:
        mode, converter, source, expected = case[:4]
        caps_lock = case[4] if len(case) > 4 else None
        actual, target = converter.convert(source, caps_lock=caps_lock)
        passed = actual == expected
        failures += 0 if passed else 1
        lines.append(
            f"[{'PASS' if passed else 'FAIL'}] {mode:8} {source!r} -> {actual!r} "
            f"(target={target!r}, expected={expected!r})"
        )

    lines.append("")
    lines.append(f"{len(cases) - failures}/{len(cases)} tests passed.")
    return failures, lines


# ---------------------------------------------------------------------------
# Application entry point
# ---------------------------------------------------------------------------

def configure_stdout():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    configure_stdout()

    if "--version" in argv:
        print(f"{APP_NAME} {VERSION}")
        return 0

    if "--test" in argv or "--self-test" in argv:
        failures, lines = run_self_tests()
        for line in lines:
            print(line)
        return 0 if failures == 0 else 1

    if tk is None:
        print(
            "tkinter is not available in this Python installation.",
            file=sys.stderr,
        )
        return 1

    SETTINGS.load()
    CONVERTER.rebuild()

    root = tk.Tk()
    app = App(root, start_minimized="--minimized" in argv)

    try:
        root.mainloop()
    finally:
        app.shutdown()

    return 0


if __name__ == "__main__":
    sys.exit(main())
