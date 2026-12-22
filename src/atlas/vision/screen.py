"""Screen capture, active window inspection, and perceptual change detection."""

from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass
from pathlib import Path

import mss
from PIL import Image, ImageChops


@dataclass(frozen=True)
class ActiveWindow:
    app_name: str
    title: str
    pid: int


def get_active_window() -> ActiveWindow:
    """Return the foreground application name, window title, and PID on Windows."""
    if sys.platform != "win32":
        return ActiveWindow(app_name="unknown", title="", pid=0)

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi

    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ActiveWindow(app_name="desktop", title="", pid=0)

    length = user32.GetWindowTextLengthW(hwnd)
    title_buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, title_buf, length + 1)

    pid = ctypes.c_ulong(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))

    app_name = "unknown"
    process_query_limited = 0x1000
    proc_handle = kernel32.OpenProcess(process_query_limited, False, pid.value)
    if proc_handle:
        try:
            exe_buf = ctypes.create_unicode_buffer(512)
            if psapi.GetModuleFileNameExW(proc_handle, None, exe_buf, 512):
                app_name = Path(exe_buf.value).stem
        finally:
            kernel32.CloseHandle(proc_handle)

    return ActiveWindow(app_name=app_name, title=title_buf.value, pid=int(pid.value))


def capture_screen(monitor_index: int = 1) -> Image.Image:
    """Capture the primary monitor (or specified monitor index) as an RGB PIL Image."""
    with mss.mss() as sct:
        idx = monitor_index if monitor_index < len(sct.monitors) else 0
        shot = sct.grab(sct.monitors[idx])
        return Image.frombytes("RGB", shot.size, shot.rgb)


def image_diff_score(img_a: Image.Image, img_b: Image.Image) -> float:
    """Compute normalized visual difference [0.0, 1.0] between two screenshots."""
    thumb_size = (64, 36)
    a = img_a.convert("L").resize(thumb_size, Image.Resampling.BILINEAR)
    b = img_b.convert("L").resize(thumb_size, Image.Resampling.BILINEAR)
    diff = ImageChops.difference(a, b)
    get_pixels = getattr(diff, "get_flattened_data", diff.getdata)
    pixels = list(get_pixels())
    if not pixels:
        return 0.0
    return sum(pixels) / (len(pixels) * 255.0)
