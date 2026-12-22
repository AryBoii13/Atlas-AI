"""Background screen watcher for continuous desktop awareness and habit logging."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Callable

from PIL import Image

from atlas.brain.ollama_client import OllamaClient, OllamaError
from atlas.config import ScreenConfig
from atlas.memory.store import MemoryStore
from atlas.vision.screen import ActiveWindow, capture_screen, get_active_window, image_diff_score


@dataclass
class ScreenState:
    app_name: str = ""
    window_title: str = ""
    summary: str = ""
    updated_at: float = 0.0
    last_image: Image.Image | None = field(default=None, repr=False)


class ScreenWatcher:
    """Monitors active window changes and visual screen diffs without saturating GPU VRAM."""

    def __init__(
        self,
        cfg: ScreenConfig,
        ollama: OllamaClient,
        memory: MemoryStore,
        on_proactive_event: Callable[[ScreenState], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.ollama = ollama
        self.memory = memory
        self.on_proactive_event = on_proactive_event

        self._state = ScreenState()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_vision_ts = 0.0

    def get_state(self) -> ScreenState:
        """Return a snapshot of the latest observed screen state."""
        with self._lock:
            return ScreenState(
                app_name=self._state.app_name,
                window_title=self._state.window_title,
                summary=self._state.summary,
                updated_at=self._state.updated_at,
                last_image=self._state.last_image,
            )

    def is_running(self) -> bool:
        """Return True while the background watcher thread is alive."""
        return bool(self._thread and self._thread.is_alive())

    def start(self) -> None:
        """Start the background watcher daemon thread."""
        if not self.cfg.enabled or self.is_running():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="atlas-screen-watcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Signal the background watcher thread to stop and clear cached screen state."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._thread = None
        with self._lock:
            self._state = ScreenState()

    def _run_loop(self) -> None:
        prev_img: Image.Image | None = None
        prev_win: ActiveWindow | None = None

        while not self._stop_event.is_set():
            try:
                win = get_active_window()
                img = capture_screen()

                window_changed = prev_win is None or (
                    win.app_name != prev_win.app_name or win.title != prev_win.title
                )
                diff = 1.0 if prev_img is None else image_diff_score(prev_img, img)
                meaningful_change = window_changed or diff >= self.cfg.change_threshold

                if window_changed and win.app_name:
                    self.memory.log_activity(
                        app_name=win.app_name,
                        window_title=win.title,
                        action_type="focus_window",
                    )

                now = time.time()
                summary = self._state.summary
                if (
                    meaningful_change
                    and (now - self._last_vision_ts) >= self.cfg.vision_cooldown_seconds
                    and not self.ollama.is_busy()
                    and self.ollama.is_available()
                ):
                    try:
                        summary = self.ollama.analyze_image(
                            img,
                            (
                                f"Active app: {win.app_name} ({win.title}). "
                                "Briefly describe in 1-2 factual sentences what the user is looking at or working on, "
                                "including any visible errors, file names, media, or 3D models."
                            ),
                        )
                        self._last_vision_ts = now
                    except OllamaError:
                        pass

                with self._lock:
                    self._state = ScreenState(
                        app_name=win.app_name,
                        window_title=win.title,
                        summary=summary,
                        updated_at=now,
                        last_image=img,
                    )

                if meaningful_change and self.cfg.proactive_mode and self.on_proactive_event:
                    self.on_proactive_event(self.get_state())

                prev_img = img
                prev_win = win
            except Exception:
                # Watcher must stay resilient across transient lock-screen or UAC desktop transitions
                pass

            self._stop_event.wait(self.cfg.poll_interval_seconds)
