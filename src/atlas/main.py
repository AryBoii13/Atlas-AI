"""CLI entrypoint and interactive runtime loop for Atlas."""

from __future__ import annotations

import argparse
from typing import Any

from atlas.actions.blender_bridge import register_blender_tools
from atlas.actions.registry import ToolRegistry
from atlas.actions.screen_actions import register_screen_tools
from atlas.actions.windows_os import register_windows_tools
from atlas.autostart import (
    autostart_status,
    disable_autostart,
    enable_autostart,
    register_autostart_tools,
)
from atlas.brain.agent import AtlasAgent
from atlas.brain.ollama_client import OllamaClient, OllamaError
from atlas.config import AtlasConfig, load_config
from atlas.memory.store import MemoryStore
from atlas.memory.trainer_export import export_sharegpt_dataset, write_ollama_modelfile
from atlas.power import (
    GlobalHotkeyListener,
    PowerController,
    classify_power_intent,
    register_power_tools,
)
from atlas.vision.watcher import ScreenState, ScreenWatcher
from atlas.voice.stt import LocalListener
from atlas.voice.tts import LocalSpeaker


def _cli_confirm(tool_name: str, args: dict[str, Any]) -> bool:
    print(f"\n[Confirm Action] Tool: {tool_name} | Args: {args}")
    ans = input("Allow Atlas to execute this? [y/N]: ").strip().lower()
    return ans in {"y", "yes"}


def build_runtime(
    cfg: AtlasConfig,
) -> tuple[AtlasAgent, ScreenWatcher, LocalSpeaker, MemoryStore, OllamaClient, PowerController]:
    """Wire together Ollama, MemoryStore, ToolRegistry, ScreenWatcher, PowerController, Speaker, and AtlasAgent."""
    memory = MemoryStore(cfg.assistant.db_path)
    ollama = OllamaClient(cfg.ollama)
    registry = ToolRegistry()

    register_windows_tools(registry, cfg.actions, memory)
    register_screen_tools(registry, ollama)
    register_blender_tools(registry, cfg.actions)

    speaker = LocalSpeaker(cfg.voice)
    agent = AtlasAgent(cfg=cfg, ollama=ollama, registry=registry, memory=memory, confirm_cb=_cli_confirm)

    def on_proactive(state: ScreenState) -> None:
        suggestion = agent.proactive_suggestion(state)
        if suggestion:
            print(f"\n[Atlas Screen Notice] {suggestion}")
            speaker.speak(suggestion)

    watcher = ScreenWatcher(cfg.screen, ollama, memory, on_proactive_event=on_proactive)

    def on_power_change(active: bool) -> None:
        msg = "Atlas is now ON." if active else "Atlas is now OFF (standby)."
        print(f"\n[{msg}]")
        speaker.speak(msg)

    power = PowerController(watcher=watcher, initial_active=cfg.power.start_active, on_state_change=on_power_change)
    register_power_tools(registry, power)
    register_autostart_tools(registry, cfg)
    return agent, watcher, speaker, memory, ollama, power


def _print_status(cfg: AtlasConfig, watcher: ScreenWatcher, power: PowerController) -> None:
    auto_on, _ = autostart_status()
    print(
        f"Atlas Power: {'ON' if power.is_active else 'OFF (standby)'} | "
        f"Screen Watcher: {'RUNNING' if watcher.is_running() else 'STOPPED'} | "
        f"Proactive: {'ON' if cfg.screen.proactive_mode else 'OFF'} | "
        f"Autostart: {'ON' if auto_on else 'OFF'} | "
        f"Hotkey: {cfg.power.hotkey if cfg.power.hotkey_enabled else 'disabled'}"
    )


def _handle_slash_command(
    raw: str,
    cfg: AtlasConfig,
    agent: AtlasAgent,
    watcher: ScreenWatcher,
    memory: MemoryStore,
    power: PowerController,
) -> bool:
    parts = raw.strip().split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1] if len(parts) > 1 else ""

    if cmd in {"/quit", "/exit"}:
        return False

    if cmd == "/help":
        print(
            "Commands:\n"
            "  /on                 - Turn Atlas ON (resume screen watching & responses)\n"
            "  /off                - Turn Atlas OFF / standby (pause screen watching & actions)\n"
            "  /toggle             - Toggle Atlas ON/OFF\n"
            "  /status             - Show Atlas power, screen watcher, autostart, and hotkey status\n"
            "  /autostart on|off   - Enable or disable starting Atlas automatically at Windows login\n"
            "  /screen             - Show latest tracked screen state\n"
            "  /proactive on|off   - Toggle proactive screen commentary\n"
            "  /habits             - Show learned desktop habits & preferences\n"
            "  /good               - Mark last Atlas reply as helpful (+1)\n"
            "  /bad [correction]   - Mark last reply bad (-1) and optionally store ideal reply\n"
            "  /export             - Export ShareGPT JSONL dataset & Modelfile for QLoRA fine-tuning\n"
            "  /quit               - Exit Atlas"
        )
        return True

    if cmd == "/on":
        if power.is_active:
            print("Atlas is already ON.")
        else:
            power.turn_on()
        return True

    if cmd == "/off":
        if not power.is_active:
            print("Atlas is already OFF (standby).")
        else:
            power.turn_off()
        return True

    if cmd == "/toggle":
        power.toggle()
        return True

    if cmd == "/status":
        _print_status(cfg, watcher, power)
        return True

    if cmd == "/autostart":
        sub = arg.strip().lower()
        if sub == "on":
            auto_args = cfg.power.autostart_args.split() if cfg.power.autostart_args.strip() else ["--proactive"]
            path = enable_autostart(cfg.root_dir, args=auto_args, minimized=cfg.power.autostart_minimized)
            print(f"Windows autostart enabled: {path}")
        elif sub == "off":
            removed = disable_autostart()
            print("Windows autostart disabled." if removed else "Windows autostart was already disabled.")
        else:
            enabled, path = autostart_status()
            print(f"Windows autostart: {'ON' if enabled else 'OFF'} ({path})")
        return True

    if cmd == "/screen":
        if not power.is_active:
            print("Atlas is currently OFF (standby). Turn ON with /on to inspect the screen.")
            return True
        st = watcher.get_state()
        print(f"App: {st.app_name} | Title: {st.window_title}\nSummary: {st.summary or '(pending)'}")
        return True

    if cmd == "/proactive":
        cfg.screen.proactive_mode = arg.lower() == "on"
        print(f"Proactive screen mode: {'ON' if cfg.screen.proactive_mode else 'OFF'}")
        return True

    if cmd == "/habits":
        print("Preferences:", memory.get_preferences())
        print("Top habits:", memory.top_habits())
        return True

    if cmd == "/good":
        ok = memory.rate_last_episode(1)
        print("Saved +1 feedback." if ok else "No episode to rate yet.")
        return True

    if cmd == "/bad":
        ok = memory.rate_last_episode(-1, corrected_reply=arg or None)
        print("Saved -1 feedback." if ok else "No episode to rate yet.")
        return True

    if cmd == "/export":
        ds_path, count = export_sharegpt_dataset(cfg)
        mf_path = write_ollama_modelfile(cfg)
        print(f"Exported {count} training examples -> {ds_path}")
        print(f"Wrote Ollama Modelfile -> {mf_path}")
        return True

    print(f"Unknown command '{cmd}'. Type /help.")
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Atlas local AI desktop assistant")
    parser.add_argument("--voice", action="store_true", help="Enable microphone wake-word loop")
    parser.add_argument("--proactive", action="store_true", help="Enable proactive screen-change suggestions")
    parser.add_argument("--no-tts", action="store_true", help="Disable spoken replies")
    parser.add_argument("--off", action="store_true", help="Start Atlas in OFF/standby mode")
    parser.add_argument(
        "--enable-autostart",
        action="store_true",
        help="Add Atlas to Windows Startup (combine with --voice/--proactive if desired) and exit",
    )
    parser.add_argument("--disable-autostart", action="store_true", help="Remove Atlas from Windows Startup and exit")
    parser.add_argument("--autostart-status", action="store_true", help="Check Windows Startup status and exit")
    args = parser.parse_args()

    cfg = load_config()
    if args.enable_autostart:
        chosen = []
        if args.voice:
            chosen.append("--voice")
        if args.proactive:
            chosen.append("--proactive")
        if args.no_tts:
            chosen.append("--no-tts")
        if args.off:
            chosen.append("--off")
        if not chosen:
            chosen = cfg.power.autostart_args.split() if cfg.power.autostart_args.strip() else ["--proactive"]
        launcher = enable_autostart(cfg.root_dir, args=chosen, minimized=cfg.power.autostart_minimized)
        print(f"Enabled Windows autostart ({' '.join(chosen)}) -> {launcher}")
        return

    if args.disable_autostart:
        removed = disable_autostart()
        print("Disabled Windows autostart." if removed else "Windows autostart was not enabled.")
        return

    if args.autostart_status:
        enabled, launcher = autostart_status()
        print(f"Windows autostart: {'ON' if enabled else 'OFF'} ({launcher})")
        return

    if args.proactive:
        cfg.screen.proactive_mode = True
    if args.no_tts:
        cfg.voice.enabled = False
    if args.off:
        cfg.power.start_active = False

    agent, watcher, speaker, memory, ollama, power = build_runtime(cfg)
    hotkey_listener = GlobalHotkeyListener(cfg.power, power.toggle)

    print(f"=== {cfg.persona.name} v0.1.0 ===")
    if ollama.is_available():
        try:
            models = ollama.list_models()
            print(f"Ollama online. Pulled models: {', '.join(models) or '(none)'}")
        except OllamaError:
            print("Ollama online.")
    else:
        print(
            f"Warning: Ollama not reachable at {cfg.ollama.base_url}. "
            f"Start Ollama and pull '{cfg.ollama.brain_model}' and '{cfg.ollama.vision_model}'."
        )

    power.apply_initial_state()
    hotkey_active = hotkey_listener.start()
    _print_status(cfg, watcher, power)
    if cfg.power.hotkey_enabled and not hotkey_active:
        print(f"Note: Global hotkey '{cfg.power.hotkey}' could not be registered (another app may hold it).")
    print("Type /help for commands.\n")

    try:
        if args.voice:
            listener = LocalListener(cfg.voice)
            print(f"Voice mode active. Say '{cfg.voice.wake_word} <command>' (Ctrl+C to stop).")
            while True:
                heard = listener.listen_once()
                if not heard:
                    continue
                matched, command = listener.strip_wake_word(heard)
                if not matched or not command:
                    continue

                power_intent = classify_power_intent(command)
                if power_intent is True:
                    if power.is_active:
                        speaker.speak("I am already on.")
                    else:
                        power.turn_on()
                    continue
                if power_intent is False:
                    if power.is_active:
                        power.turn_off()
                    continue

                if not power.is_active:
                    continue

                print(f"\nYou (voice): {command}")
                try:
                    reply = agent.run_turn(command, screen=watcher.get_state())
                    print(f"Atlas: {reply}")
                    speaker.speak(reply)
                except Exception as exc:
                    print(f"\n[Error] {exc}")
        else:
            while True:
                prompt_label = "\nYou [ON]: " if power.is_active else "\nYou [OFF]: "
                try:
                    user_text = input(prompt_label).strip()
                except EOFError:
                    break
                if not user_text:
                    continue
                if user_text.startswith("/"):
                    if not _handle_slash_command(user_text, cfg, agent, watcher, memory, power):
                        break
                    continue

                power_intent = classify_power_intent(user_text)
                if power_intent is True:
                    if power.is_active:
                        print("Atlas is already ON.")
                    else:
                        power.turn_on()
                    continue
                if power_intent is False:
                    if not power.is_active:
                        print("Atlas is already OFF (standby).")
                    else:
                        power.turn_off()
                    continue

                if not power.is_active:
                    print(f"Atlas is OFF (standby). Type /on, say 'turn on', or press {cfg.power.hotkey} to wake me.")
                    continue

                try:
                    reply = agent.run_turn(user_text, screen=watcher.get_state())
                    print(f"Atlas: {reply}")
                    speaker.speak(reply)
                except Exception as exc:
                    print(f"\n[Error] {exc}")
    except KeyboardInterrupt:
        print("\nShutting down Atlas...")
    finally:
        hotkey_listener.stop()
        watcher.stop()


if __name__ == "__main__":
    main()
