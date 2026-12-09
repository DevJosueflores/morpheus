"""Lightweight terminal voice: system text-to-speech, no models or deps.

Uses whatever the operating system already provides — `say` on macOS,
`espeak-ng`/`espeak`/`spd-say` on Linux. On Windows or systems without a
TTS command this is a graceful no-op: the chat keeps working in text.
"""

from __future__ import annotations

import shutil
import subprocess
from typing import Optional

_CANDIDATES = ("say", "espeak-ng", "espeak", "spd-say")


def find_tts() -> Optional[str]:
    """Return the first available system TTS command, or None."""
    for candidate in _CANDIDATES:
        path = shutil.which(candidate)
        if path:
            return path
    return None


def speak(text: str) -> bool:
    """Speak text with the system TTS. Returns False if unavailable."""
    command = find_tts()
    if not command or not text.strip():
        return False
    args = [command]
    if "espeak" in command:
        args += ["-v", "pt-br"]
    elif command.endswith("spd-say"):
        args += ["-l", "pt-BR"]
    args.append(text)
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True
