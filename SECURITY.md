# Security & Privacy Policy

Atlas runs **100% locally** on your machine. Keep the following safeguards in mind when modifying or sharing this repository:

## Never Commit Personal Runtime Data
- `data/` (SQLite memory `atlas_memory.db`, window titles, learned habits, screenshots, and exported fine-tuning datasets) is ignored by `.gitignore`. Never force-add it to Git.
- Never store API keys, tokens (such as `HF_TOKEN`), or personal filesystem paths in tracked files. Use `.env` locally (see `.env.example`).

## Execution Guardrails
- High-impact tools (`run_blender_script`, `send_hotkey`, `type_text`, `set_windows_autostart`) set `requires_confirmation=True` by default (`actions.confirm_destructive: true` in `config/atlas.yaml`).
- The Blender Bridge add-on (`addons/atlas_blender_bridge.py`) binds strictly to `127.0.0.1:9876` (localhost only). Do not expose it on `0.0.0.0` or untrusted networks.

## Reporting a Vulnerability
If you discover a security issue, please open a private security advisory on GitHub instead of posting exploit details in a public issue.
