"""TCP bridge client for sending Blender Python (bpy) design scripts to Blender."""

from __future__ import annotations

import json
import socket

from atlas.actions.registry import ToolRegistry
from atlas.config import ActionsConfig


def send_blender_command(host: str, port: int, code: str, timeout: float = 60.0) -> str:
    """Send a bpy Python script to the Atlas Blender Bridge add-on."""
    payload = json.dumps({"code": code}).encode("utf-8") + b"\n"
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(payload)
            chunks: list[bytes] = []
            while True:
                data = sock.recv(4096)
                if not data:
                    break
                chunks.append(data)
                if b"\n" in data:
                    break
        raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
        if not raw:
            return "Blender returned an empty response."
        resp = json.loads(raw)
        if resp.get("ok"):
            return f"Blender executed successfully.\nOutput: {resp.get('output', '')}\nObjects: {resp.get('objects', [])}"
        return f"Blender error: {resp.get('error', 'unknown error')}"
    except OSError as exc:
        return (
            f"Could not connect to Blender bridge at {host}:{port} ({exc}). "
            "Open Blender and enable the 'Atlas Blender Bridge' add-on (addons/atlas_blender_bridge.py)."
        )


def register_blender_tools(registry: ToolRegistry, cfg: ActionsConfig) -> None:
    """Register 3D modeling / CAD scripting tools for Blender."""
    registry.register(
        name="run_blender_script",
        description=(
            "Execute a Blender Python (bpy) script inside the running Blender instance via the Atlas Bridge "
            "to create, modify, arrange, or render 3D models."
        ),
        parameters={
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Valid Blender Python code using 'import bpy'.",
                },
            },
            "required": ["code"],
        },
        handler=lambda code: send_blender_command(cfg.blender_host, cfg.blender_port, code),
        requires_confirmation=True,
    )
