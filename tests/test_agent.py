from pathlib import Path
from typing import Any

from atlas.actions.registry import ToolRegistry
from atlas.brain.agent import AtlasAgent
from atlas.config import load_config
from atlas.memory.store import MemoryStore
from atlas.vision.watcher import ScreenState


class FakeOllama:
    def __init__(self) -> None:
        self.calls: list[list[dict[str, Any]]] = []

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None, model: str | None = None):
        self.calls.append(list(messages))
        if len(self.calls) == 1:
            return {
                "message": {
                    "role": "assistant",
                    "tool_calls": [{"function": {"name": "ping", "arguments": {"target": "blender"}}}],
                }
            }
        return {"message": {"role": "assistant", "content": "Pinged blender successfully."}}


def test_agent_executes_tool_call_with_screen_context(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    cfg = load_config(tmp_path)
    memory = MemoryStore(cfg.assistant.db_path)
    registry = ToolRegistry()
    registry.register(
        name="ping",
        description="Ping target",
        parameters={"type": "object", "properties": {"target": {"type": "string"}}},
        handler=lambda target: f"pong:{target}",
    )
    fake_ollama = FakeOllama()
    agent = AtlasAgent(cfg=cfg, ollama=fake_ollama, registry=registry, memory=memory)

    screen = ScreenState(app_name="blender", window_title="robot_arm.blend", summary="3D robotic arm mesh")
    reply = agent.run_turn("Check the active app", screen=screen)

    assert reply == "Pinged blender successfully."
    assert "robot_arm.blend" in fake_ollama.calls[0][-1]["content"]
    episodes = memory.recent_episodes()
    assert len(episodes) == 1
    assert episodes[0]["screen_app"] == "blender"
