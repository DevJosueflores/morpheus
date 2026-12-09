"""Voice/persona menu for the central agent.

Morpheus is the default chief/coordinator. Each person can choose how
their agent presents and speaks: a menu of feminine and masculine
personas, each with its own natural/human voice equalization preset
(voice preference + rate + pitch), or a custom name. Presets only tune
the browser/system voice that already exists on the user's device —
no voice cloning, no bundled models.
"""

from __future__ import annotations

from typing import Any

# rate: speechSynthesis rate multiplier (1.0 = normal).
# pitch: speechSynthesis pitch multiplier (1.0 = normal).
# voice_hints: substrings preferred when scoring device voices.
PERSONAS: dict[str, dict[str, Any]] = {
    "morpheus": {
        "name": "Morpheus", "gender": "any", "rate": 0.98, "pitch": 0.95,
        "equalization": "chief: calm, clear, slightly deep",
        "voice_hints": ["natural", "neural", "premium"],
        "greeting": "Olá, eu sou o Morpheus, o agente central da comunidade.",
    },
    # -- feminine menu ---------------------------------------------------
    "lucy": {
        "name": "Lucy", "gender": "female", "rate": 1.0, "pitch": 1.12,
        "equalization": "bright and friendly",
        "voice_hints": ["francisca", "luciana", "female", "feminina"],
        "greeting": "Olá, eu sou a Lucy.",
    },
    "debora": {
        "name": "Débora", "gender": "female", "rate": 0.94, "pitch": 1.02,
        "equalization": "warm and measured",
        "voice_hints": ["maria", "fernanda", "female", "feminina"],
        "greeting": "Olá, eu sou a Débora.",
    },
    "flavia": {
        "name": "Flávia", "gender": "female", "rate": 1.06, "pitch": 1.18,
        "equalization": "lively and expressive",
        "voice_hints": ["camila", "vitoria", "vitória", "female"],
        "greeting": "Olá, eu sou a Flávia.",
    },
    "carolina": {
        "name": "Carolina", "gender": "female", "rate": 0.97, "pitch": 1.06,
        "equalization": "soft and articulate",
        "voice_hints": ["luciana", "francisca", "female", "feminina"],
        "greeting": "Olá, eu sou a Carolina.",
    },
    "veronica": {
        "name": "Verônica", "gender": "female", "rate": 0.92, "pitch": 0.98,
        "equalization": "serene and confident",
        "voice_hints": ["maria", "fernanda", "female", "feminina"],
        "greeting": "Olá, eu sou a Verônica.",
    },
    # -- masculine menu --------------------------------------------------
    "renan": {
        "name": "Renan", "gender": "male", "rate": 1.02, "pitch": 0.92,
        "equalization": "young and energetic",
        "voice_hints": ["felipe", "daniel", "male", "masculina"],
        "greeting": "Olá, eu sou o Renan.",
    },
    "carlos": {
        "name": "Carlos", "gender": "male", "rate": 0.95, "pitch": 0.86,
        "equalization": "deep and steady",
        "voice_hints": ["antonio", "antônio", "male", "masculina"],
        "greeting": "Olá, eu sou o Carlos.",
    },
    "lupe": {
        "name": "Lupe", "gender": "male", "rate": 1.0, "pitch": 0.96,
        "equalization": "relaxed and clear",
        "voice_hints": ["daniel", "felipe", "male", "masculina"],
        "greeting": "Olá, eu sou o Lupe.",
    },
    "diogo": {
        "name": "Diogo", "gender": "male", "rate": 1.08, "pitch": 0.9,
        "equalization": "quick and direct",
        "voice_hints": ["felipe", "antonio", "male", "masculina"],
        "greeting": "Olá, eu sou o Diogo.",
    },
}

PERSONA_KEYS = list(PERSONAS)


def persona_catalog() -> list[dict[str, Any]]:
    """Menu entries for UI/CLI, default chief first."""
    return [{"key": key, **spec} for key, spec in PERSONAS.items()]


def get_persona(key: str) -> dict[str, Any]:
    spec = PERSONAS.get((key or "morpheus").lower())
    if spec is None:
        raise ValueError(f"unknown persona: {key}")
    return {"key": (key or "morpheus").lower(), **spec}
