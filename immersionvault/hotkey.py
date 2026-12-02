"""Global hotkey via the Win32 RegisterHotKey API (no system-wide keyboard hook)."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
HOTKEY_ID = 1

_MODIFIERS = {
    "ctrl": MOD_CONTROL, "control": MOD_CONTROL, "shift": MOD_SHIFT,
    "alt": MOD_ALT, "win": MOD_WIN, "meta": MOD_WIN,
}
_NAMED_KEYS = {
    "space": 0x20, "tab": 0x09, "return": 0x0D, "enter": 0x0D,
    "ins": 0x2D, "insert": 0x2D, "del": 0x2E, "delete": 0x2E,
    "home": 0x24, "end": 0x23, "pgup": 0x21, "pgdown": 0x22,
}


class HotkeyError(Exception):
    """The hotkey could not be registered (usually taken by another program)."""


def parse_hotkey(text: str) -> tuple[int, int]:
    parts = [p.strip() for p in text.split("+")]
    if len(parts) < 2 or not all(parts):
        raise ValueError("Use at least one modifier (Ctrl, Shift, Alt, Win) plus a key")
    modifiers = 0
    for name in parts[:-1]:
        flag = _MODIFIERS.get(name.lower())
        if flag is None:
            raise ValueError(f"Unknown modifier: {name}")
        modifiers |= flag
    key = parts[-1]
    lowered = key.lower()
    if lowered in _NAMED_KEYS:
        return modifiers, _NAMED_KEYS[lowered]
    if len(key) == 1 and key.isascii() and key.isalnum():
        return modifiers, ord(key.upper())
    if lowered.startswith("f") and lowered[1:].isdigit() and 1 <= int(lowered[1:]) <= 24:
        return modifiers, 0x6F + int(lowered[1:])
    raise ValueError(f"Unsupported key: {key}")


_KEY_ALIASES = {"control": "ctrl", "meta": "win", "escape": "esc", "return": "enter"}


def _combo(text: str) -> tuple[frozenset[str], str]:
    parts = [_KEY_ALIASES.get(p, p) for p in (q.strip().lower() for q in text.split("+"))]
    return frozenset(parts[:-1]), parts[-1]


def validate_open_existing_key(key: str, capture_hotkey: str) -> str | None:
    """Error message for the capture window's 'Open existing' key, or None if it is usable."""
    key = key.strip()
    if not key:
        return "Choose a key for 'Open existing card'."
    modifiers, base = _combo(key)
    if base in ("enter", "esc"):  # aliases already map Return/Escape onto these
        return "That key is already used by the capture window."
    is_function_key = base.startswith("f") and base[1:].isdigit() and 1 <= int(base[1:]) <= 12
    if not modifiers & {"ctrl", "alt"} and not is_function_key:
        return "Use Ctrl or Alt with a letter or number, or a function key (F1–F12)."
    if capture_hotkey.strip() and _combo(key) == _combo(capture_hotkey):
        return "That is already your capture hotkey."
    return None


class _HotkeyFilter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                self._callback()
                return True, 0
        return False, 0


class GlobalHotkey(QObject):
    triggered = Signal()

    def __init__(self, app: QCoreApplication):
        super().__init__()
        self._user32 = ctypes.windll.user32
        self._filter = _HotkeyFilter(self.triggered.emit)
        app.installNativeEventFilter(self._filter)
        self._registered = False

    def register(self, text: str) -> None:
        modifiers, vk = parse_hotkey(text)
        self.unregister()
        if not self._user32.RegisterHotKey(None, HOTKEY_ID, modifiers | MOD_NOREPEAT, vk):
            raise HotkeyError(f"{text} is already used by another program")
        self._registered = True

    def unregister(self) -> None:
        if self._registered:
            self._user32.UnregisterHotKey(None, HOTKEY_ID)
            self._registered = False
