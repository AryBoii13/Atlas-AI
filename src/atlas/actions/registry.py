"""Tool registration and safe execution registry for Atlas actions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


ConfirmCallback = Callable[[str, dict[str, Any]], bool]


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., str]
    requires_confirmation: bool = False


@dataclass
class ToolRegistry:
    """Holds all tools Atlas can invoke and exports Ollama-compatible JSON schemas."""

    _tools: dict[str, ToolSpec] = field(default_factory=dict)

    def register(
        self,
        *,
        name: str,
        description: str,
        parameters: dict[str, Any],
        handler: Callable[..., str],
        requires_confirmation: bool = False,
    ) -> None:
        self._tools[name] = ToolSpec(
            name=name,
            description=description,
            parameters=parameters,
            handler=handler,
            requires_confirmation=requires_confirmation,
        )

    def schemas(self) -> list[dict[str, Any]]:
        """Return tool definitions in Ollama / OpenAI function-calling schema."""
        return [
            {
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": spec.description,
                    "parameters": spec.parameters,
                },
            }
            for spec in self._tools.values()
        ]

    def execute(
        self,
        name: str,
        arguments: dict[str, Any],
        confirm_destructive: bool = True,
        confirm_cb: ConfirmCallback | None = None,
    ) -> str:
        """Invoke a registered tool with optional confirmation guardrails."""
        spec = self._tools.get(name)
        if not spec:
            return f"Error: unknown tool '{name}'."

        if spec.requires_confirmation and confirm_destructive:
            if confirm_cb is None:
                return f"Cancelled '{name}': confirmation callback is unavailable."
            if not confirm_cb(name, arguments):
                return f"Cancelled '{name}': user declined confirmation."

        try:
            return str(spec.handler(**arguments))
        except TypeError as exc:
            return f"Invalid arguments for '{name}': {exc}"
        except Exception as exc:
            return f"Tool '{name}' failed: {exc}"
