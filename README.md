# Atlas — Local Screen-Aware AI Assistant

Atlas is a local, modular AI assistant built from scratch in Python for Windows, tuned for **4 GB VRAM** laptops (e.g., NVIDIA Quadro P2000).

## Capabilities Implemented
- **Master ON / OFF & Windows Autostart (`atlas/power.py`, `atlas/autostart.py`)**:
  - Toggle Atlas ON/OFF anytime via Windows global hotkey (`Ctrl+Alt+A`, configurable in `config/atlas.yaml`), CLI (`/on`, `/off`, `/toggle`, `/status`), or voice (`"Atlas, turn off"` / `"Atlas, wake up"`).
  - Auto-start Atlas when Windows boots/logs in via `atlas --enable-autostart` (or `/autostart on` inside Atlas).
  - Turning Atlas OFF immediately stops screen capture/VLM monitoring and clears cached screen state.
- **Identity & Voice (`config/persona.yaml`, `atlas/voice/`)**: Custom Atlas persona, Windows SAPI5 / `pyttsx3` TTS, and CPU `int8` `faster-whisper` STT with `"atlas"` wake word so GPU VRAM stays free for Ollama.
- **Screen Awareness (`atlas/vision/`)**: Background `ScreenWatcher` tracks the active Windows app/title, detects visual screen changes, runs on-demand local VLM analysis (`moondream` by default, swapped cleanly in 4 GB VRAM), and optionally makes proactive suggestions (`--proactive`).
- **Laptop & Document Actions (`atlas/actions/windows_os.py`, `screen_actions.py`)**:
  - Open desktop apps (`open_application`)
  - Search local folders (`Documents`, `Desktop`, `Downloads`) and open files related to what's on screen (`find_and_open_document`)
  - Play local music/playlists or open Spotify / YouTube Music (`play_music`, `control_media`)
  - Guarded keyboard hotkeys & typing (`send_hotkey`, `type_text`)
- **Blender Design Bridge (`addons/atlas_blender_bridge.py`, `atlas/actions/blender_bridge.py`)**: Localhost TCP bridge allowing Atlas to execute `bpy` Python scripts safely on Blender's main thread.
- **Memory & Self-Learning (`atlas/memory/`)**: SQLite episodic logs, preference memory, habit tracking, `/good` & `/bad <ideal reply>` feedback, and `/export` to ShareGPT JSONL + Ollama `Modelfile` for QLoRA fine-tuning.

## Quick Setup (Windows)

1. **Pull local models in Ollama** (sized for 4 GB VRAM):
   ```powershell
   ollama pull qwen2.5:3b
   ollama pull moondream
   ```
2. **Clone and create virtual environment**:
   ```powershell
   git clone https://github.com/<your-username>/atlas.git
   cd atlas
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -e ".[voice,gui-control,dev]"
   ```
3. **Run Atlas**:
   ```powershell
   # Text + TTS + Screen Watcher
   atlas

   # Voice wake-word mode + proactive screen awareness
   atlas --voice --proactive
   ```
4. **(Optional) Enable Blender Bridge**:
   In Blender: `Edit -> Preferences -> Add-ons -> Install...` and select `addons/atlas_blender_bridge.py`, then enable **Atlas Blender Bridge**.
