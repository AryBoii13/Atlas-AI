"""Atlas Blender Bridge Add-on.

Install inside Blender:
  Edit -> Preferences -> Add-ons -> Install... -> select this file -> enable "Atlas Blender Bridge".
Once enabled, Atlas can send `bpy` scripts to 127.0.0.1:9876 to build and modify 3D scenes live.
"""

bl_info = {
    "name": "Atlas Blender Bridge",
    "author": "Atlas AI",
    "version": (0, 1, 0),
    "blender": (3, 6, 0),
    "location": "Background TCP Server (127.0.0.1:9876)",
    "description": "Allows local Atlas AI assistant to execute bpy scripts safely on Blender's main thread.",
    "category": "System",
}

import contextlib
import io
import json
import queue
import socket
import threading
import traceback

import bpy

_HOST = "127.0.0.1"
_PORT = 9876
_CMD_QUEUE: queue.Queue[tuple[str, threading.Event, dict]] = queue.Queue()
_SERVER_THREAD: threading.Thread | None = None
_STOP_EVENT = threading.Event()


def _execute_queued_commands() -> float:
    """Run queued bpy commands on Blender's main thread."""
    while not _CMD_QUEUE.empty():
        code, done_event, result_box = _CMD_QUEUE.get_nowait()
        stdout_buf = io.StringIO()
        try:
            namespace = {"bpy": bpy}
            with contextlib.redirect_stdout(stdout_buf):
                exec(compile(code, "<atlas_bpy>", "exec"), namespace)
            result_box["ok"] = True
            result_box["output"] = stdout_buf.getvalue().strip()
            result_box["objects"] = [obj.name for obj in bpy.data.objects]
        except Exception:
            result_box["ok"] = False
            result_box["error"] = traceback.format_exc()
        finally:
            done_event.set()
    return 0.1


def _handle_client(conn: socket.socket) -> None:
    try:
        raw = b""
        while not raw.endswith(b"\n"):
            chunk = conn.recv(4096)
            if not chunk:
                break
            raw += chunk
        if not raw:
            return
        req = json.loads(raw.decode("utf-8"))
        code = req.get("code", "")
        done = threading.Event()
        result_box: dict = {}
        _CMD_QUEUE.put((code, done, result_box))
        done.wait(timeout=55.0)
        if not done.is_set():
            result_box = {"ok": False, "error": "Timed out waiting for Blender main thread."}
        conn.sendall(json.dumps(result_box).encode("utf-8") + b"\n")
    except Exception as exc:
        with contextlib.suppress(OSError):
            conn.sendall(json.dumps({"ok": False, "error": str(exc)}).encode("utf-8") + b"\n")
    finally:
        with contextlib.suppress(OSError):
            conn.close()


def _server_loop() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((_HOST, _PORT))
        srv.listen(4)
        srv.settimeout(0.5)
        while not _STOP_EVENT.is_set():
            try:
                conn, _ = srv.accept()
                threading.Thread(target=_handle_client, args=(conn,), daemon=True).start()
            except socket.timeout:
                continue


def register() -> None:
    global _SERVER_THREAD
    _STOP_EVENT.clear()
    if not bpy.app.timers.is_registered(_execute_queued_commands):
        bpy.app.timers.register(_execute_queued_commands, persistent=True)
    _SERVER_THREAD = threading.Thread(target=_server_loop, daemon=True)
    _SERVER_THREAD.start()


def unregister() -> None:
    _STOP_EVENT.set()
    if bpy.app.timers.is_registered(_execute_queued_commands):
        bpy.app.timers.unregister(_execute_queued_commands)


if __name__ == "__main__":
    register()
