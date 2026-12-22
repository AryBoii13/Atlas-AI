"""Screen inspection and guarded desktop GUI input tools for Atlas."""

from __future__ import annotations

from atlas.actions.registry import ToolRegistry
from atlas.brain.ollama_client import OllamaClient, OllamaError
from atlas.vision.screen import capture_screen, get_active_window


def register_screen_tools(registry: ToolRegistry, ollama: OllamaClient) -> None:
    """Register on-demand screen vision and guarded keyboard/mouse tools."""

    def inspect_screen(question: str = "Describe what is currently on the screen and any actionable context.") -> str:
        win = get_active_window()
        img = capture_screen()
        try:
            analysis = ollama.analyze_image(
                img,
                f"Active window: {win.app_name} - '{win.title}'.\nQuestion: {question}",
            )
            return f"Active window: {win.app_name} ({win.title})\nVision: {analysis}"
        except OllamaError as exc:
            return f"Active window: {win.app_name} ({win.title})\nVision unavailable: {exc}"

    def send_hotkey(keys: list[str]) -> str:
        import pyautogui

        pyautogui.hotkey(*keys)
        return f"Sent hotkey: {'+'.join(keys)}"

    def type_text(text: str, press_enter: bool = False) -> str:
        import pyautogui

        pyautogui.write(text, interval=0.02)
        if press_enter:
            pyautogui.press("enter")
        return f"Typed text ({len(text)} chars)."

    registry.register(
        name="inspect_screen",
        description="Capture the current laptop screen right now and analyze what is visible.",
        parameters={
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "Specific detail to look for on the screen.",
                },
            },
        },
        handler=inspect_screen,
    )

    registry.register(
        name="send_hotkey",
        description="Press a keyboard shortcut on the active window (e.g. ['ctrl', 's']).",
        parameters={
            "type": "object",
            "properties": {
                "keys": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Key names in order, e.g. ['ctrl', 'c'].",
                },
            },
            "required": ["keys"],
        },
        handler=send_hotkey,
        requires_confirmation=True,
    )

    registry.register(
        name="type_text",
        description="Type text into the currently focused window.",
        parameters={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to type."},
                "press_enter": {"type": "boolean", "description": "Whether to press Enter afterwards."},
            },
            "required": ["text"],
        },
        handler=type_text,
        requires_confirmation=True,
    )
