"""Persona & identity prompt builder for Atlas."""

from __future__ import annotations

from atlas.config import PersonaConfig


def build_system_prompt(
    persona: PersonaConfig,
    preferences: dict[str, str] | None = None,
    habits: list[dict] | None = None,
) -> str:
    """Assemble Atlas's identity, behavioral directives, and learned user preferences."""
    directives = "\n".join(f"- {d}" for d in persona.core_directives) or "- Be helpful, concise, and action-oriented."
    style_lines = "\n".join(f"- {k.replace('_', ' ').title()}: {v}" for k, v in persona.voice_style.items())

    sections = [
        f"You are {persona.name}, a {persona.role}.",
        f"Voice & Style:\n{style_lines}" if style_lines else "",
        f"Core Directives:\n{directives}",
    ]

    if preferences:
        pref_lines = "\n".join(f"- {k}: {v}" for k, v in preferences.items())
        sections.append(f"Learned User Preferences:\n{pref_lines}")

    if habits:
        habit_lines = "\n".join(
            f"- {h['app_name']} ({h['action_type']}) around {h['hour_local']:02d}:00 ({h['hits']}x)"
            for h in habits
        )
        sections.append(f"Observed User Habits:\n{habit_lines}")

    return "\n\n".join(s for s in sections if s)
