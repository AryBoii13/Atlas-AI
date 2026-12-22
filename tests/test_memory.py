import json
from pathlib import Path

from atlas.config import load_config
from atlas.memory.store import MemoryStore
from atlas.memory.trainer_export import export_sharegpt_dataset, write_ollama_modelfile


def test_memory_episodes_preferences_habits_and_export(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    cfg = load_config(tmp_path)
    store = MemoryStore(cfg.assistant.db_path)

    store.set_preference("music_app", "Spotify")
    assert store.get_preferences() == {"music_app": "Spotify"}

    ep_id = store.log_episode(
        user_input="Open my blender notes",
        assistant_reply="Opened blender_notes.md.",
        screen_app="blender",
        screen_title="scene.blend",
        screen_summary="3D viewport with cube mesh",
        tool_calls=[{"name": "find_and_open_document", "arguments": {"query": "blender notes"}}],
    )
    assert ep_id >= 1
    assert store.rate_last_episode(1) is True

    store.log_activity(app_name="blender", window_title="a.blend", action_type="focus_window")
    store.log_activity(app_name="blender", window_title="b.blend", action_type="focus_window")
    habits = store.top_habits()
    assert len(habits) == 1
    assert habits[0]["app_name"] == "blender"
    assert habits[0]["hits"] == 2

    out_path, count = export_sharegpt_dataset(cfg)
    assert count == 1
    row = json.loads(out_path.read_text(encoding="utf-8").strip())
    assert len(row["conversations"]) == 3
    assert "blender" in row["conversations"][1]["value"]

    mf = write_ollama_modelfile(cfg)
    assert mf.exists()
    assert "Atlas" in mf.read_text(encoding="utf-8")
