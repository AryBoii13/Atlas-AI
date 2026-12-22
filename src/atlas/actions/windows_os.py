"""Windows OS, document search, media control, and memory preference actions for Atlas."""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import urllib.parse
import webbrowser
from pathlib import Path

from atlas.actions.registry import ToolRegistry
from atlas.config import ActionsConfig
from atlas.memory.store import MemoryStore

KNOWN_WINDOWS_APPS: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "cmd": ["cmd.exe"],
    "powershell": ["powershell.exe"],
    "vscode": ["code", "Code.exe"],
    "code": ["code", "Code.exe"],
    "chrome": ["chrome.exe"],
    "edge": ["msedge.exe"],
    "firefox": ["firefox.exe"],
    "spotify": ["Spotify.exe"],
    "blender": ["blender.exe"],
    "vlc": ["vlc.exe"],
    "freecad": ["FreeCAD.exe"],
    "paint": ["mspaint.exe"],
}

MEDIA_VK_CODES: dict[str, int] = {
    "play_pause": 0xB3,
    "next": 0xB0,
    "previous": 0xB1,
    "stop": 0xB2,
    "volume_mute": 0xAD,
    "volume_down": 0xAE,
    "volume_up": 0xAF,
}

TEXT_READABLE_EXTS = {".txt", ".md", ".py", ".json", ".yaml", ".yml", ".csv", ".log", ".scad"}
AUDIO_EXTS = {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".m3u", ".m3u8"}


def _start_menu_shortcuts() -> list[Path]:
    dirs = [
        Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        Path(os.environ.get("PROGRAMDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
    ]
    links: list[Path] = []
    for base in dirs:
        if base.exists():
            links.extend(base.rglob("*.lnk"))
    return links


def _iter_files(roots: list[str], max_files: int = 3000) -> list[Path]:
    found: list[Path] = []
    for raw_root in roots:
        root = Path(raw_root).expanduser()
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.is_file():
                found.append(path)
                if len(found) >= max_files:
                    return found
    return found


def open_application(app_name: str) -> str:
    """Launch a desktop application by name, alias, PATH binary, or Start Menu shortcut."""
    key = app_name.strip().lower()
    candidates = KNOWN_WINDOWS_APPS.get(key, [app_name.strip()])

    for candidate in candidates:
        resolved = shutil.which(candidate)
        if resolved:
            subprocess.Popen([resolved], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return f"Opened application: {app_name} ({resolved})"

    if sys.platform == "win32":
        for lnk in _start_menu_shortcuts():
            if key in lnk.stem.lower():
                os.startfile(str(lnk))  # type: ignore[attr-defined]
                return f"Opened application shortcut: {lnk.stem}"

        # Fallback: ask Windows shell to resolve registered App Paths (e.g. winword, excel, blender)
        try:
            os.startfile(app_name.strip())  # type: ignore[attr-defined]
            return f"Launched '{app_name}' via Windows shell."
        except OSError:
            pass

    return f"Could not find application '{app_name}'. Provide the full executable path or install it."


def find_and_open_document(
    query: str,
    document_roots: list[str],
    open_top_match: bool = True,
) -> str:
    """Search local document folders for files matching a topic/filename and optionally open the best match."""
    terms = [t.lower() for t in query.split() if len(t) >= 2]
    if not terms:
        return "Please provide a descriptive search query."

    scored: list[tuple[int, Path]] = []
    for file_path in _iter_files(document_roots):
        name_lower = file_path.name.lower()
        score = sum(5 for t in terms if t in name_lower)
        if score == 0 and file_path.suffix.lower() in TEXT_READABLE_EXTS:
            try:
                if file_path.stat().st_size <= 250_000:
                    snippet = file_path.read_text(encoding="utf-8", errors="ignore")[:8000].lower()
                    score += sum(2 for t in terms if t in snippet)
            except OSError:
                continue
        if score > 0:
            scored.append((score, file_path))

    if not scored:
        return f"No local documents matched '{query}'."

    scored.sort(key=lambda item: item[0], reverse=True)
    top_paths = [p for _, p in scored[:5]]
    top_file = top_paths[0]

    if open_top_match:
        if sys.platform == "win32":
            os.startfile(str(top_file))  # type: ignore[attr-defined]
        else:
            webbrowser.open(top_file.as_uri())

    listing = "\n".join(f"- {p}" for p in top_paths)
    action_note = f"Opened top match: {top_file}" if open_top_match else "Top matches found:"
    return f"{action_note}\n{listing}"


def play_music(query: str, music_roots: list[str]) -> str:
    """Play a matching local song/playlist from Music folders, or open Spotify/YouTube Music search."""
    terms = [t.lower() for t in query.split() if len(t) >= 2]
    local_matches = [
        p
        for p in _iter_files(music_roots)
        if p.suffix.lower() in AUDIO_EXTS and all(t in p.name.lower() for t in terms)
    ]
    if local_matches:
        chosen = local_matches[0]
        if sys.platform == "win32":
            os.startfile(str(chosen))  # type: ignore[attr-defined]
        return f"Playing local audio/playlist: {chosen}"

    encoded = urllib.parse.quote_plus(query)
    if shutil.which("Spotify.exe") or (
        sys.platform == "win32" and any("spotify" in s.stem.lower() for s in _start_menu_shortcuts())
    ):
        uri = f"spotify:search:{encoded}"
        os.startfile(uri)  # type: ignore[attr-defined]
        return f"Opened Spotify search for '{query}'."

    url = f"https://music.youtube.com/search?q={encoded}"
    webbrowser.open(url)
    return f"Opened YouTube Music search for '{query}'."


def control_media(command: str) -> str:
    """Control system media playback or volume via Windows virtual media keys."""
    cmd = command.strip().lower()
    vk = MEDIA_VK_CODES.get(cmd)
    if vk is None:
        valid = ", ".join(MEDIA_VK_CODES.keys())
        return f"Unknown media command '{command}'. Valid commands: {valid}"

    if sys.platform != "win32":
        return f"Media key '{cmd}' simulated (non-Windows platform)."

    keyeventf_keyup = 0x0002
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, keyeventf_keyup, 0)
    return f"Sent media command: {cmd}"


def register_windows_tools(
    registry: ToolRegistry,
    cfg: ActionsConfig,
    memory: MemoryStore,
) -> None:
    """Register OS, document, media, browser, and preference memory tools."""
    registry.register(
        name="open_application",
        description="Open an application on the user's Windows laptop (e.g. blender, vscode, spotify, chrome, notepad).",
        parameters={
            "type": "object",
            "properties": {
                "app_name": {"type": "string", "description": "Name of the application to open."},
            },
            "required": ["app_name"],
        },
        handler=lambda app_name: open_application(app_name),
    )

    registry.register(
        name="find_and_open_document",
        description=(
            "Search the user's local folders (Documents, Desktop, Downloads) for files or notes "
            "related to a topic or what is on screen, and open the best match."
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Keywords, project name, or filename to search for."},
                "open_top_match": {
                    "type": "boolean",
                    "description": "Whether to open the best matching file immediately (default true).",
                },
            },
            "required": ["query"],
        },
        handler=lambda query, open_top_match=True: find_and_open_document(
            query=query,
            document_roots=cfg.document_roots,
            open_top_match=open_top_match,
        ),
    )

    registry.register(
        name="play_music",
        description="Play a local song/playlist or search and play music in Spotify / YouTube Music.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Song name, artist, genre, or playlist name."},
            },
            "required": ["query"],
        },
        handler=lambda query: play_music(query=query, music_roots=cfg.music_roots),
    )

    registry.register(
        name="control_media",
        description="Control active media playback or volume: play_pause, next, previous, stop, volume_up, volume_down, volume_mute.",
        parameters={
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Media command name."},
            },
            "required": ["command"],
        },
        handler=lambda command: control_media(command),
    )

    registry.register(
        name="open_url",
        description="Open a web URL in the user's default browser.",
        parameters={
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "Full http/https URL to open."},
            },
            "required": ["url"],
        },
        handler=lambda url: (webbrowser.open(url), f"Opened URL: {url}")[1],
    )

    registry.register(
        name="remember_preference",
        description="Save a user preference, habit, or personal fact into long-term memory.",
        parameters={
            "type": "object",
            "properties": {
                "key": {"type": "string", "description": "Short preference key, e.g. 'music_app' or 'favorite_playlist'."},
                "value": {"type": "string", "description": "Preference value to remember."},
            },
            "required": ["key", "value"],
        },
        handler=lambda key, value: (memory.set_preference(key, value), f"Remembered {key} = {value}")[1],
    )
