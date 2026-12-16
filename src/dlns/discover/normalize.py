"""Turn free-text labels from sources into the registry's closed vocabularies.

Each function returns ``None`` when the label says nothing we recognise: an unknown stays
unknown instead of being guessed.
"""

import re

from dlns.registry.enums import Region, SeriesFormat, Stage

#: Checked in order; the first keyword found in the lower-cased label wins.
_STAGE_KEYWORDS: tuple[tuple[str, Stage], ...] = (
    ("final", Stage.FINALS),
    ("challenger", Stage.CHALLENGER),
    ("qualif", Stage.QUALIFIER),
    ("on stream", Stage.ON_STREAM),
    ("group", Stage.GROUP_STAGE),
    ("playoff", Stage.PLAYOFFS),
)
_GAME_NUMBER_RE = re.compile(r"^game\s*(\d{1,2})$", re.IGNORECASE)
_URL_RE = re.compile(r"^https?://\S+$")
_BEST_OF = {1: SeriesFormat.BO1, 3: SeriesFormat.BO3, 5: SeriesFormat.BO5}


def slugify(name: str) -> str:
    """Registry slug of a name: ``"POPPERS' PUPILS"`` -> ``"poppers-pupils"``.

    Apostrophes are dropped rather than turned into hyphens so possessives stay one word.
    Returns an empty string when the name has no letter or digit.
    """
    without_apostrophes = re.sub("['\u2019]", "", name.casefold())
    return re.sub(r"[^a-z0-9]+", "-", without_apostrophes).strip("-")


def parse_stage(label: str | None) -> Stage | None:
    """Stage named by labels such as ``Finals``, ``EU - FINALS`` or ``Challenger Match``."""
    if label is None:
        return None
    lowered = " ".join(label.casefold().split())
    return next((stage for keyword, stage in _STAGE_KEYWORDS if keyword in lowered), None)


def parse_region(label: str | None) -> Region | None:
    """Region code in any case (``eu`` -> ``EU``); ``None`` for anything else."""
    if label is None:
        return None
    try:
        return Region(label.strip().upper())
    except ValueError:
        return None


def parse_game_number(label: object) -> int | None:
    """Number in ``Game 2`` / ``GAME 2`` (or a bare int); ``None`` for any other label."""
    if isinstance(label, int) and not isinstance(label, bool):
        return label if label >= 1 else None
    if not isinstance(label, str):
        return None
    match = _GAME_NUMBER_RE.match(label.strip())
    return int(match.group(1)) if match and int(match.group(1)) >= 1 else None


def parse_best_of(value: object) -> SeriesFormat:
    """Format for an explicit best-of count; ``unknown`` when it is absent or unsupported."""
    if isinstance(value, int) and not isinstance(value, bool):
        return _BEST_OF.get(value, SeriesFormat.UNKNOWN)
    return SeriesFormat.UNKNOWN


def clean_url(value: object) -> str | None:
    """A usable ``http(s)`` link, or ``None`` for blanks and anything malformed."""
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped if _URL_RE.match(stripped) else None
