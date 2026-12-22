from pathlib import Path

from atlas.actions.registry import ToolRegistry
from atlas.autostart import (
    autostart_status,
    build_startup_script,
    disable_autostart,
    enable_autostart,
    register_autostart_tools,
)
from atlas.config import load_config


def test_build_startup_script_formats_minimized_and_args(tmp_path: Path) -> None:
    script = build_startup_script(tmp_path, args=["--voice", "--proactive"], minimized=True)
    assert 'start "Atlas AI" /min' in script
    assert "--voice --proactive" in script
    assert str((tmp_path / ".venv" / "Scripts" / "atlas.exe").resolve()) in script

    script_normal = build_startup_script(tmp_path, args=["--proactive"], minimized=False)
    assert " /min " not in script_normal


def test_enable_status_and_disable_autostart(tmp_path: Path) -> None:
    startup_dir = tmp_path / "Startup"
    enabled, path = autostart_status(startup_dir=startup_dir)
    assert enabled is False

    created = enable_autostart(tmp_path, args=["--voice", "--proactive"], startup_dir=startup_dir)
    assert created == path
    assert created.exists()
    assert autostart_status(startup_dir=startup_dir)[0] is True

    assert disable_autostart(startup_dir=startup_dir) is True
    assert autostart_status(startup_dir=startup_dir)[0] is False
    assert disable_autostart(startup_dir=startup_dir) is False


def test_register_autostart_tools_requires_confirmation_and_calls_helpers(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "config").mkdir()
    cfg = load_config(tmp_path)
    reg = ToolRegistry()
    register_autostart_tools(reg, cfg)

    monkeypatch.setattr(
        "atlas.autostart.enable_autostart",
        lambda root, args=None, minimized=True: tmp_path / "AtlasAI.bat",
    )
    monkeypatch.setattr("atlas.autostart.disable_autostart", lambda: True)

    declined = reg.execute("set_windows_autostart", {"enabled": True}, confirm_cb=lambda n, a: False)
    assert "declined" in declined

    enabled_msg = reg.execute("set_windows_autostart", {"enabled": True}, confirm_cb=lambda n, a: True)
    assert "Enabled" in enabled_msg

    disabled_msg = reg.execute("set_windows_autostart", {"enabled": False}, confirm_cb=lambda n, a: True)
    assert "Disabled" in disabled_msg
