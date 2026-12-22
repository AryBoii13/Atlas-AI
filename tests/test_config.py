from pathlib import Path

from atlas.config import load_config


def test_load_config_reads_atlas_and_persona(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir()
    (cfg_dir / "atlas.yaml").write_text(
        "ollama:\n  brain_model: qwen2.5:3b\n  low_vram_swap: true\n",
        encoding="utf-8",
    )
    (cfg_dir / "persona.yaml").write_text(
        "name: Atlas\nrole: Desktop Companion\n",
        encoding="utf-8",
    )

    cfg = load_config(tmp_path)
    assert cfg.persona.name == "Atlas"
    assert cfg.ollama.brain_model == "qwen2.5:3b"
    assert cfg.ollama.low_vram_swap is True
    assert cfg.assistant.data_dir.exists()
