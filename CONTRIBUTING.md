# Contributing to Atlas

Thanks for contributing!

## Local Development Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest -v
```

## Guidelines
- Keep changes modular under `src/atlas/` and include unit tests under `tests/`.
- Do not commit `data/`, `.venv/`, `.env`, local database files, or personal usernames/paths.
- Keep `requires_confirmation=True` on any new tool that modifies files, system state, GUI inputs, or external software.
