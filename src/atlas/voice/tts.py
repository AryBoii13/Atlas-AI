"""Local Text-to-Speech (TTS) engine for Atlas with built-in Windows SAPI5 support."""

from __future__ import annotations

import subprocess
import sys

from atlas.config import VoiceConfig


class LocalSpeaker:
    """Speaks Atlas responses locally using Windows SAPI5 or pyttsx3."""

    def __init__(self, cfg: VoiceConfig) -> None:
        self.cfg = cfg
        self._pyttsx3_engine = None

    def speak(self, text: str) -> None:
        """Speak the given text aloud according to configured TTS backend."""
        clean = " ".join(text.strip().split())
        if not clean or not self.cfg.enabled or self.cfg.tts_backend == "none":
            return

        if self.cfg.tts_backend == "pyttsx3":
            self._speak_pyttsx3(clean)
            return

        if self.cfg.tts_backend == "sapi" and sys.platform == "win32":
            self._speak_windows_sapi(clean)

    def _speak_windows_sapi(self, text: str) -> None:
        escaped = text.replace("'", "''")
        rate_sapi = max(-10, min(10, int((self.cfg.tts_rate - 175) / 15)))
        hint = self.cfg.tts_voice_hint.replace("'", "''")
        ps_script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Rate = {rate_sapi}; "
            f"$v = $s.GetInstalledVoices() | Where-Object {{ $_.VoiceInfo.Name -like '*{hint}*' }} | Select-Object -First 1; "
            "if ($v) { $s.SelectVoice($v.VoiceInfo.Name) }; "
            f"$s.Speak('{escaped}')"
        )
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creation_flags,
            check=False,
        )

    def _speak_pyttsx3(self, text: str) -> None:
        if self._pyttsx3_engine is None:
            import pyttsx3

            engine = pyttsx3.init()
            engine.setProperty("rate", self.cfg.tts_rate)
            hint = self.cfg.tts_voice_hint.lower()
            for voice in engine.getProperty("voices") or []:
                if hint in voice.name.lower():
                    engine.setProperty("voice", voice.id)
                    break
            self._pyttsx3_engine = engine
        self._pyttsx3_engine.say(text)
        self._pyttsx3_engine.runAndWait()
