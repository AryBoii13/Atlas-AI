"""Local Speech-to-Text (STT) using CPU int8 faster-whisper to preserve GPU VRAM."""

from __future__ import annotations

from atlas.config import VoiceConfig


class LocalListener:
    """Captures microphone audio and transcribes locally with faster-whisper."""

    def __init__(self, cfg: VoiceConfig) -> None:
        self.cfg = cfg
        self._model = None

    def _ensure_model(self) -> None:
        if self._model is not None:
            return
        from faster_whisper import WhisperModel

        self._model = WhisperModel(
            self.cfg.stt_model,
            device=self.cfg.stt_device,
            compute_type=self.cfg.stt_compute_type,
        )

    def listen_once(self, seconds: float | None = None) -> str:
        """Record audio from default mic and return transcribed text."""
        import numpy as np
        import sounddevice as sd

        duration = seconds or self.cfg.listen_seconds
        frames = int(duration * self.cfg.sample_rate)
        audio = sd.rec(frames, samplerate=self.cfg.sample_rate, channels=1, dtype="float32")
        sd.wait()

        mono = np.squeeze(audio)
        self._ensure_model()
        segments, _ = self._model.transcribe(mono, language="en", vad_filter=True)
        text = " ".join(seg.text.strip() for seg in segments).strip()
        return text

    def strip_wake_word(self, text: str) -> tuple[bool, str]:
        """Check if wake word is present and return (matched, remaining_command)."""
        wake = self.cfg.wake_word.strip().lower()
        lowered = text.strip().lower()
        if not wake:
            return True, text.strip()
        if lowered.startswith(wake):
            remainder = text.strip()[len(wake) :].lstrip(" ,:.-")
            return True, remainder
        if f" {wake} " in f" {lowered} ":
            idx = lowered.find(wake)
            remainder = text[idx + len(wake) :].lstrip(" ,:.-")
            return True, remainder
        return False, text.strip()
