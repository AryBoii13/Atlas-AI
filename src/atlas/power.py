"""Master ON/OFF power state controller, voice intent matcher, and Windows global hotkey."""

from __future__ import annotations

import ctypes
import sys
import threading
from typing import Callable

from atlas.actions.registry import ToolRegistry
from atlas.config import PowerConfig
from atlas.vision.watcher import ScreenWatcher

_TURN_ON_PHRASES = {
    "on",
    "turn on",
    "switch on",
    "power on",
    "wake up",
    "wake",
    "resume",
    "activate",
    "start",
    "start listening",
}

_TURN_OFF_PHRASES = {
    "off",
    "turn off",
    "switch off",
    "power off",
    "go to sleep",
    "sleep",
    "standby",
    "stand by",
    "pause",
    "stop watching",
    "mute",
}

_MODIFIERS = {
    "alt": 0x0001,
    "ctrl": 0x0002,
    "control": 0x0002,
    "shift": 0x0004,
    "win": 0x0008,
}


def classify_power_intent(text: str) -> bool | None:
    """Return True for explicit turn-on, False for turn-off, or None for normal requests."""
    normalized = " ".join(text.strip().lower().rstrip(".!?").split())
    if normalized in _TURN_ON_PHRASES:
        return True
    if normalized in _TURN_OFF_PHRASES:
        return False
    return None


def parse_hotkey(hotkey: str) -> tuple[int, int]:
    """Parse a hotkey string like 'ctrl+alt+a' into Win32 (modifiers, virtual_key)."""
    parts = [p.strip().lower() for p in hotkey.split("+") if p.strip()]
    if not parts:
        raise ValueError("Hotkey string cannot be empty.")

    mods = 0
    key_part = parts[-1]
    for mod in parts[:-1]:
        if mod not in _MODIFIERS:
            raise ValueError(f"Unsupported hotkey modifier '{mod}' in '{hotkey}'.")
        mods |= _MODIFIERS[mod]

    if len(key_part) == 1 and key_part.isalnum():
        vk = ord(key_part.upper())
    elif key_part.startswith("f") and key_part[1:].isdigit() and 1 <= int(key_part[1:]) <= 12:
        vk = 0x6F + int(key_part[1:])
    else:
        raise ValueError(f"Unsupported hotkey key '{key_part}' in '{hotkey}'.")

    return mods, vk


class PowerController:
    """Thread-safe master ON/OFF switch coordinating Atlas's screen watcher and responsiveness."""

    def __init__(
        self,
        watcher: ScreenWatcher,
        initial_active: bool = True,
        on_state_change: Callable[[bool], None] | None = None,
    ) -> None:
        self._watcher = watcher
        self._lock = threading.Lock()
        self._active = initial_active
        self._on_state_change = on_state_change

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._active

    def apply_initial_state(self) -> None:
        """Start or keep stopped the screen watcher based on initial power state."""
        if self.is_active:
            self._watcher.start()
        else:
            self._watcher.stop()

    def set_active(self, active: bool) -> bool:
        """Set Atlas ON (True) or OFF/standby (False). Returns the resulting state."""
        changed = False
        with self._lock:
            if self._active != active:
                self._active = active
                changed = True

        if active:
            self._watcher.start()
        else:
            self._watcher.stop()

        if changed and self._on_state_change:
            self._on_state_change(active)
        return active

    def turn_on(self) -> bool:
        return self.set_active(True)

    def turn_off(self) -> bool:
        return self.set_active(False)

    def toggle(self) -> bool:
        return self.set_active(not self.is_active)


class GlobalHotkeyListener:
    """Listens for a system-wide Windows hotkey (default Ctrl+Alt+A) to toggle Atlas ON/OFF."""

    _HOTKEY_ID = 0x4154  # 'AT'
    _WM_HOTKEY = 0x0312
    _WM_QUIT = 0x0012

    def __init__(self, cfg: PowerConfig, on_trigger: Callable[[], None]) -> None:
        self.cfg = cfg
        self.on_trigger = on_trigger
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()

    def start(self) -> bool:
        """Start the Win32 hotkey listener thread. Returns False if unsupported or invalid."""
        if sys.platform != "win32" or not self.cfg.hotkey_enabled:
            return False
        try:
            mods, vk = parse_hotkey(self.cfg.hotkey)
        except ValueError:
            return False

        self._ready.clear()
        self._thread = threading.Thread(
            target=self._run_message_loop,
            args=(mods, vk),
            name="atlas-hotkey-listener",
            daemon=True,
        )
        self._thread.start()
        self._ready.wait(timeout=2.0)
        return self._thread.is_alive()

    def stop(self) -> None:
        """Stop the Win32 message loop cleanly."""
        if sys.platform == "win32" and self._thread_id is not None:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, self._WM_QUIT, 0, 0)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None
        self._thread_id = None

    def _run_message_loop(self, mods: int, vk: int) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = int(kernel32.GetCurrentThreadId())

        # MOD_NOREPEAT (0x4000) prevents repeated triggers while keys are held
        registered = bool(user32.RegisterHotKey(None, self._HOTKEY_ID, mods | 0x4000, vk))
        self._ready.set()
        if not registered:
            return

        class MSG(ctypes.Structure):
            _fields_ = [
                ("hwnd", ctypes.c_void_p),
                ("message", ctypes.c_uint),
                ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_ssize_t),
                ("time", ctypes.c_uint),
                ("pt_x", ctypes.c_long),
                ("pt_y", ctypes.c_long),
            ]

        msg = MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == self._WM_HOTKEY and msg.wParam == self._HOTKEY_ID:
                    self.on_trigger()
        finally:
            user32.UnregisterHotKey(None, self._HOTKEY_ID)


def register_power_tools(registry: ToolRegistry, power: PowerController) -> None:
    """Allow Atlas to turn itself off/standby when asked conversationally."""

    def set_atlas_power(active: bool) -> str:
        state = power.set_active(active)
        return "Atlas is now ON (active)." if state else "Atlas is now OFF (standby)."

    registry.register(
        name="set_atlas_power",
        description="Turn Atlas active monitoring ON or OFF (standby/sleep mode).",
        parameters={
            "type": "object",
            "properties": {
                "active": {
                    "type": "boolean",
                    "description": "True to turn Atlas ON, False to put Atlas into OFF/standby mode.",
                },
            },
            "required": ["active"],
        },
        handler=set_atlas_power,
    )
