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


def speak(text: str, voice_name: Optional[str] = None,
          rate: Optional[int] = None,
          pitch: Optional[float] = None) -> bool:
    """Speak text with the system TTS. Returns False if unavailable.

    ``voice_name``/``rate`` are passed only where the system TTS supports
    them: ``say -v <name> -r <wpm>``, ``espeak-ng -v <voice> -s <wpm>``,
    ``spd-say -l <lang> -r <-100..100>`` (rate mapped from wpm).
    """
    command = find_tts()
    if not command or not text.strip():
        return False
    args = [command]
    if "espeak" in command:
        args += ["-v", voice_name or "pt-br"]
        if rate:
            args += ["-s", str(int(rate))]
        if pitch:
            args += ["-p", str(max(0, min(99, int(50 * pitch))))]
    elif command.endswith("spd-say"):
        args += ["-l", voice_name or "pt-BR"]
        if rate:
            args += ["-r", str(max(-100, min(100, int(rate) - 175)))]
        if pitch:
            args += ["-p", str(max(-100, min(100, int((pitch - 1) * 100))))]
    elif command.endswith("say"):
        if voice_name:
            args += ["-v", voice_name]
        if rate:
            args += ["-r", str(int(rate))]
    args.append(text)
    try:
        subprocess.Popen(args, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True
