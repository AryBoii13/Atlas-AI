import subprocess
import sys

from atlas.config import VoiceConfig
from atlas.voice.tts import LocalSpeaker


def test_sapi_tts_uses_create_no_window_without_hiding_parent_console(monkeypatch) -> None:
    captured: dict = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setattr(sys, "platform", "win32")

    speaker = LocalSpeaker(VoiceConfig(enabled=True, tts_backend="sapi"))
    speaker.speak("Hello Boss")

    assert "-WindowStyle" not in captured["cmd"]
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        assert captured["kwargs"]["creationflags"] == subprocess.CREATE_NO_WINDOW
