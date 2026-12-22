from pathlib import Path

import pytest

from atlas.actions.registry import ToolRegistry
from atlas.config import load_config
from atlas.power import (
    PowerController,
    classify_power_intent,
    parse_hotkey,
    register_power_tools,
)


class DummyWatcher:
    def __init__(self) -> None:
        self.running = False
        self.starts = 0
        self.stops = 0

    def start(self) -> None:
        self.running = True
        self.starts += 1

    def stop(self) -> None:
        self.running = False
        self.stops += 1


def test_power_controller_switches_watcher_and_fires_callback() -> None:
    watcher = DummyWatcher()
    events: list[bool] = []
    power = PowerController(watcher=watcher, initial_active=True, on_state_change=events.append)

    power.apply_initial_state()
    assert watcher.running is True
    assert watcher.starts == 1

    assert power.turn_off() is False
    assert watcher.running is False
    assert watcher.stops == 1
    assert events == [False]

    assert power.toggle() is True
    assert watcher.running is True
    assert watcher.starts == 2
    assert events == [False, True]


def test_classify_power_intent() -> None:
    assert classify_power_intent("turn on") is True
    assert classify_power_intent("Wake up!") is True
    assert classify_power_intent("go to sleep") is False
    assert classify_power_intent("Turn off.") is False
    assert classify_power_intent("open blender") is None


def test_parse_hotkey_and_config(tmp_path: Path) -> None:
    mods, vk = parse_hotkey("ctrl+alt+a")
    assert mods == 0x0002 | 0x0001
    assert vk == ord("A")

    mods_f, vk_f = parse_hotkey("ctrl+shift+f5")
    assert mods_f == 0x0002 | 0x0004
    assert vk_f == 0x74

    with pytest.raises(ValueError):
        parse_hotkey("badmod+a")

    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    (cfg_dir / "atlas.yaml").write_text(
        "power:\n  start_active: false\n  hotkey: ctrl+shift+a\n",
        encoding="utf-8",
    )
    cfg = load_config(tmp_path)
    assert cfg.power.start_active is False
    assert cfg.power.hotkey == "ctrl+shift+a"


def test_register_power_tools() -> None:
    watcher = DummyWatcher()
    power = PowerController(watcher=watcher, initial_active=True)
    reg = ToolRegistry()
    register_power_tools(reg, power)

    res = reg.execute("set_atlas_power", {"active": False})
    assert "OFF" in res
    assert power.is_active is False
