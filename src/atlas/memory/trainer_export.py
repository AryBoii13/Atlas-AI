"""Export curated Atlas interaction logs for local QLoRA fine-tuning and Ollama packaging."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from atlas.brain.persona import build_system_prompt
from atlas.config import AtlasConfig


def export_sharegpt_dataset(
    cfg: AtlasConfig,
    output_path: Path | None = None,
    min_rating: int = 0,
) -> tuple[Path, int]:
    """Export positive/neutral episodes into ShareGPT JSONL suitable for Unsloth/TRL QLoRA."""
    out = output_path or (cfg.assistant.data_dir / "atlas_finetune_sharegpt.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    system_prompt = build_system_prompt(cfg.persona, preferences={})

    conn = sqlite3.connect(cfg.assistant.db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT user_input, screen_app, screen_title, screen_summary,
                   assistant_reply, tool_calls_json, rating
            FROM episodes
            WHERE outcome = 'ok' AND rating >= ?
            ORDER BY id ASC
            """,
            (min_rating,),
        ).fetchall()
    finally:
        conn.close()

    count = 0
    with out.open("w", encoding="utf-8") as f:
        for row in rows:
            ctx_parts = []
            if row["screen_app"] or row["screen_title"]:
                ctx_parts.append(f"[Active Window: {row['screen_app']} | {row['screen_title']}]")
            if row["screen_summary"]:
                ctx_parts.append(f"[Screen Summary: {row['screen_summary']}]")
            user_msg = "\n".join(ctx_parts + [row["user_input"]]).strip()

            tool_calls: list[dict[str, Any]] = json.loads(row["tool_calls_json"] or "[]")
            assistant_msg = row["assistant_reply"]
            if tool_calls:
                assistant_msg = f"<tool_trace>{json.dumps(tool_calls, ensure_ascii=False)}</tool_trace>\n{assistant_msg}"

            record = {
                "conversations": [
                    {"from": "system", "value": system_prompt},
                    {"from": "human", "value": user_msg},
                    {"from": "gpt", "value": assistant_msg},
                ]
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1

    return out, count


def write_ollama_modelfile(cfg: AtlasConfig, base_model_or_gguf: str | None = None) -> Path:
    """Write an Ollama Modelfile encoding Atlas's custom identity and tuned defaults."""
    base_ref = base_model_or_gguf or cfg.ollama.brain_model
    system_prompt = build_system_prompt(cfg.persona, preferences={}).replace('"""', '\\"""')
    modelfile_path = cfg.assistant.data_dir / "Modelfile.atlas"
    content = (
        f"FROM {base_ref}\n"
        f"PARAMETER temperature {cfg.ollama.temperature}\n"
        f'SYSTEM """\n{system_prompt}\n"""\n'
    )
    modelfile_path.write_text(content, encoding="utf-8")
    return modelfile_path
