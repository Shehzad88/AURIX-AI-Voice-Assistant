"""Simple configurable wake-phrase gate applied to recognized utterances."""

from __future__ import annotations

import re


def remove_wake_word(transcript: str, wake_word: str) -> str | None:
    """Return the command after a leading wake phrase, or None if absent."""
    phrase = " ".join(str(wake_word or "").split()).strip()
    raw = str(transcript or "").strip()
    if not phrase:
        return raw
    pattern = r"^\s*" + re.escape(phrase) + r"(?:\b|[,;:])\s*[,;:]?\s*"
    match = re.match(pattern, raw, flags=re.IGNORECASE)
    return raw[match.end():].strip() if match else None
