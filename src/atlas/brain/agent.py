"""Core Atlas agent loop combining persona, screen context, tool calling, and memory."""

from __future__ import annotations

from typing import Any

from atlas.actions.registry import ConfirmCallback, ToolRegistry
from atlas.brain.ollama_client import OllamaClient, OllamaError
from atlas.brain.persona import build_system_prompt
from atlas.config import AtlasConfig
from atlas.memory.store import MemoryStore
from atlas.vision.watcher import ScreenState


class AtlasAgent:
    """Orchestrates Atlas reasoning, screen grounding, tool execution, and episodic learning."""

    def __init__(
        self,
        cfg: AtlasConfig,
        ollama: OllamaClient,
        registry: ToolRegistry,
        memory: MemoryStore,
        confirm_cb: ConfirmCallback | None = None,
    ) -> None:
        self.cfg = cfg
        self.ollama = ollama
        self.registry = registry
        self.memory = memory
        self.confirm_cb = confirm_cb

    def _build_messages(self, user_input: str, screen: ScreenState | None) -> list[dict[str, Any]]:
        system_prompt = build_system_prompt(
            self.cfg.persona,
            preferences=self.memory.get_preferences(),
            habits=self.memory.top_habits(),
        )
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]

        for ep in self.memory.recent_episodes(limit=4):
            messages.append({"role": "user", "content": ep["user_input"]})
            messages.append({"role": "assistant", "content": ep["assistant_reply"]})

        context_lines: list[str] = []
        if screen and (screen.app_name or screen.window_title or screen.summary):
            context_lines.append(
                f"[Live Screen Context] Active App: {screen.app_name or 'unknown'} | "
                f"Window Title: {screen.window_title or 'none'}"
            )
            if screen.summary:
                context_lines.append(f"[Screen Summary]: {screen.summary}")

        content = "\n".join(context_lines + [f"User: {user_input}"]) if context_lines else user_input
        messages.append({"role": "user", "content": content})
        return messages

    def run_turn(
        self,
        user_input: str,
        screen: ScreenState | None = None,
        max_tool_rounds: int = 5,
    ) -> str:
        """Process a user request with multi-step tool calling and log the episode."""
        messages = self._build_messages(user_input, screen)
        tools = self.registry.schemas()
        executed_tools: list[dict[str, Any]] = []
        reply = ""
        outcome = "ok"

        try:
            for _ in range(max_tool_rounds):
                response = self.ollama.chat(messages=messages, tools=tools)
                msg = response.get("message", {}) or {}
                tool_calls = msg.get("tool_calls") or []

                if not tool_calls:
                    reply = (msg.get("content") or "").strip() or "Done."
                    break

                messages.append(msg)
                for call in tool_calls:
                    fn = call.get("function", {}) or {}
                    tool_name = fn.get("name", "")
                    args = fn.get("arguments") or {}
                    if not isinstance(args, dict):
                        args = {}

                    result = self.registry.execute(
                        tool_name,
                        args,
                        confirm_destructive=self.cfg.actions.confirm_destructive,
                        confirm_cb=self.confirm_cb,
                    )
                    executed_tools.append({"name": tool_name, "arguments": args, "result": result})
                    messages.append({"role": "tool", "content": result})
            else:
                reply = "I reached the maximum number of tool steps for that request."
        except OllamaError as exc:
            outcome = "error"
            reply = f"Local model error: {exc}"

        self.memory.log_episode(
            user_input=user_input,
            assistant_reply=reply,
            screen_app=screen.app_name if screen else "",
            screen_title=screen.window_title if screen else "",
            screen_summary=screen.summary if screen else "",
            tool_calls=executed_tools,
            outcome=outcome,
        )
        return reply

    def proactive_suggestion(self, screen: ScreenState) -> str | None:
        """Evaluate whether a notable screen change warrants a brief helpful suggestion."""
        if not screen.summary:
            return None
        prompt = (
            "The user's screen just changed. Based on the Live Screen Context, if there is an obvious, "
            "useful action you can offer (e.g., opening related docs, debugging a visible error, "
            "or assisting in Blender), state one brief 1-sentence offer. "
            "If nothing helpful stands out, reply with exactly: NONE"
        )
        messages = self._build_messages(prompt, screen)
        try:
            resp = self.ollama.chat(messages=messages, tools=None)
            text = ((resp.get("message", {}) or {}).get("content") or "").strip()
            if not text or text.upper() == "NONE":
                return None
            return text
        except OllamaError:
            return None
