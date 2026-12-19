"""Turn OCR strings into values. Pure functions: every rule here has a unit test.

A parser returns None when the text is not a plausible value for the field. Callers keep
the raw text, so a rejected reading is still stored as an observation, never guessed at.
"""

from __future__ import annotations

import re

# Characters that OCR confuses with digits in the HUD font.
_DIGIT_FIXES = str.maketrans(
    {"O": "0", "o": "0", "D": "0", "I": "1", "l": "1", "|": "1", "S": "5", "B": "8", "G": "6"}
)

_CLOCK = re.compile(r"^(\d{1,3})[:;.](\d{2})$")
_NUMBER = re.compile(r"^(\d{1,3})(?:[.,](\d))?")
_MATCH_ID = re.compile(r"(\d{7,10})")


def parse_clock(text: str) -> int | None:
    """`9:32` -> 572 seconds. Minutes may exceed 59; seconds must be 00-59."""
    cleaned = text.strip().replace(" ", "").translate(_DIGIT_FIXES)
    m = _CLOCK.match(cleaned)
    if not m:
        return None
    minutes, seconds = int(m.group(1)), int(m.group(2))
    if seconds > 59 or minutes > 120:
        return None
    return minutes * 60 + seconds


def parse_team_souls(text: str) -> int | None:
    """Team total as shown in thousands: `38k` -> 38000. The `k` glyph is often misread, so
    only the leading integer is used; a decimal point never appears in this field."""
    # No letter-to-digit repair here: the misread suffix (`kt`, `lt`, `H`) would become digits.
    cleaned = text.strip().lstrip("*+ ")
    m = re.match(r"^(\d{1,3})(?!\d)", cleaned)
    if not m:
        return None
    return int(m.group(1)) * 1000


def parse_player_souls(text: str) -> int | None:
    """Player souls: `600` (below 1k, shown raw), `8.1k`, `14k`.

    The suffix is unreliable, so the unit comes from the number's shape: a decimal or a value
    below 100 means thousands; a three-digit integer is raw souls (players start at 600 and
    the HUD switches to `1.0k` at 1000)."""
    cleaned = text.strip()  # no letter-to-digit repair, as for team souls
    m = _NUMBER.match(cleaned)
    if not m:
        return None
    whole, tenth = int(m.group(1)), m.group(2)
    if tenth is not None:
        if whole >= 100:
            return None
        return whole * 1000 + int(tenth) * 100
    if whole >= 100:
        return whole
    return whole * 1000


def parse_match_id(text: str) -> int | None:
    """`MATCH: 112691800` -> 112691800. Returns None unless a 7-10 digit run is present.
    The engine additionally requires the ID to repeat across frames and, when a registry is
    available, to be a known match."""
    if "MATCH" not in text.upper().replace(" ", "")[:8] and not text.strip()[:1].isdigit():
        return None
    tail = text.split(":", 1)[-1] if ":" in text else text
    # Digits only: a repaired ID could name a different real match.
    m = _MATCH_ID.search(tail.replace(" ", ""))
    return int(m.group(1)) if m else None


def normalize_name(text: str) -> str:
    """Team-name key for matching: lower-case letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", text.lower())
