"""Configuration loading and path resolution for Atlas."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class AssistantConfig:
    name: str = "Atlas"
    data_dir: Path = Path("data")
    db_path: Path = Path("data/atlas_memory.db")
    screenshots_dir: Path = Path("data/screenshots")


@dataclass
class OllamaConfig:
    base_url: str = "http://127.0.0.1:11434"
    brain_model: str = "qwen2.5:3b"
    vision_model: str = "moondream"
    low_vram_swap: bool = True
    num_ctx: int = 4096
    timeout_seconds: float = 240.0
    temperature: float = 0.3


@dataclass
class ScreenConfig:
    enabled: bool = True
    poll_interval_seconds: float = 2.5
    change_threshold: float = 0.08
    vision_cooldown_seconds: float = 15.0
    proactive_mode: bool = False
    save_snapshots: bool = False


@dataclass
class VoiceConfig:
    enabled: bool = True
    wake_word: str = "atlas"
    stt_model: str = "base"
    stt_device: str = "cpu"
    stt_compute_type: str = "int8"
    sample_rate: int = 16000
    listen_seconds: float = 5.0
    tts_backend: str = "sapi"
    tts_rate: int = 185
    tts_voice_hint: str = "David"


@dataclass
class ActionsConfig:
    confirm_destructive: bool = True
    document_roots: list[str] = field(default_factory=lambda: ["~/Documents", "~/Desktop", "~/Downloads"])
    music_roots: list[str] = field(default_factory=lambda: ["~/Music"])
    blender_host: str = "127.0.0.1"
    blender_port: int = 9876


@dataclass
class PersonaConfig:
    name: str = "Atlas"
    role: str = "Personal local AI systems operator"
    voice_style: dict[str, str] = field(default_factory=dict)
    core_directives: list[str] = field(default_factory=list)


@dataclass
class PowerConfig:
    start_active: bool = True
    hotkey_enabled: bool = True
    hotkey: str = "ctrl+alt+a"
    autostart_args: str = "--proactive"
    autostart_minimized: bool = True


@dataclass
class AtlasConfig:
    root_dir: Path
    assistant: AssistantConfig = field(default_factory=AssistantConfig)
    ollama: OllamaConfig = field(default_factory=OllamaConfig)
    screen: ScreenConfig = field(default_factory=ScreenConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    actions: ActionsConfig = field(default_factory=ActionsConfig)
    persona: PersonaConfig = field(default_factory=PersonaConfig)
    power: PowerConfig = field(default_factory=PowerConfig)

    def ensure_dirs(self) -> None:
        """Create required runtime directories."""
        self.assistant.data_dir.mkdir(parents=True, exist_ok=True)
        self.assistant.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.assistant.screenshots_dir.mkdir(parents=True, exist_ok=True)


def _merge_dataclass(cls: type[Any], data: dict[str, Any] | None) -> Any:
    if not data:
        return cls()
    valid_fields = {f for f in cls.__dataclass_fields__}
    filtered = {k: v for k, v in data.items() if k in valid_fields}
    return cls(**filtered)


def load_config(root_dir: str | Path | None = None) -> AtlasConfig:
    """Load Atlas and persona YAML configs relative to the project root."""
    base = Path(root_dir) if root_dir else Path(__file__).resolve().parents[2]
    atlas_yaml = base / "config" / "atlas.yaml"
    persona_yaml = base / "config" / "persona.yaml"

    raw_atlas: dict[str, Any] = {}
    if atlas_yaml.exists():
        raw_atlas = yaml.safe_load(atlas_yaml.read_text(encoding="utf-8")) or {}

    raw_persona: dict[str, Any] = {}
    if persona_yaml.exists():
        raw_persona = yaml.safe_load(persona_yaml.read_text(encoding="utf-8")) or {}

    assistant_cfg = _merge_dataclass(AssistantConfig, raw_atlas.get("assistant"))
    assistant_cfg.data_dir = (base / assistant_cfg.data_dir).resolve()
    assistant_cfg.db_path = (base / assistant_cfg.db_path).resolve()
    assistant_cfg.screenshots_dir = (base / assistant_cfg.screenshots_dir).resolve()

    cfg = AtlasConfig(
        root_dir=base.resolve(),
        assistant=assistant_cfg,
        ollama=_merge_dataclass(OllamaConfig, raw_atlas.get("ollama")),
        screen=_merge_dataclass(ScreenConfig, raw_atlas.get("screen")),
        voice=_merge_dataclass(VoiceConfig, raw_atlas.get("voice")),
        actions=_merge_dataclass(ActionsConfig, raw_atlas.get("actions")),
        persona=_merge_dataclass(PersonaConfig, raw_persona),
        power=_merge_dataclass(PowerConfig, raw_atlas.get("power")),
    )
    cfg.ensure_dirs()
    return cfg
