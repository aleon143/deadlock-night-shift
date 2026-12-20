"""Which kill-feed style a broadcast draws, decided once across frames.

The two readers do not tell the styles apart from one frame. The compact reader
(`killfeed_compact.py`) finds nothing on most frames of a compact broadcast (an empty feed),
and the full-panel reader (`killfeed.read_killfeed`) then misreads scenery on those frames:
on week 40 it gave 7, 4 and 15 `rejuv_claimed` entries and 1, 5 and 4 `rift_secured`
entries, e.g. a claim at confidence 0.85 on 85214988 at game time 12 (a yellow wall, no
feed on screen). The style is a property of the broadcast, so it is kept across frames:

- A frame is evidence for the compact style when the compact reader finds a kill on it,
  and for the full style when the compact reader finds nothing and the full reader finds a
  kill. Kills are the evidence because the readers' other kinds are where they misfire.
- The first style with `CONFIRM_FRAMES` frames of evidence is confirmed and kept for the
  rest of the broadcast. Use one `FeedStyle` per broadcast (a new recording, a new one).
- Until then, `read_killfeed` passes compact lines and full-reader kills, and withholds the
  full reader's other kinds (claims, objectives, urns, ...).

On the seven cached games the first confirmation never went the wrong way: the compact
reader finds no kill on the finals frames, the full reader none on week 40.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

Style = Literal["unknown", "full", "compact"]

CONFIRM_FRAMES = 3  # frames of kill evidence that confirm a style (a kill line stays ~5 s)


@dataclass
class FeedStyle:
    """Kill-feed style of one broadcast. Deterministic: depends only on the frames seen."""

    style: Style = "unknown"
    compact_frames: int = 0  # frames with a compact kill line
    full_frames: int = 0  # frames with a full-reader kill line and no compact line
    confirm_frames: int = CONFIRM_FRAMES

    @property
    def confirmed(self) -> bool:
        return self.style != "unknown"

    def observe(self, compact: Sequence, full: Sequence) -> Style:
        """Record one frame's entries from each reader (`full` only read when `compact` is
        empty); returns the style after it. A confirmed style never changes."""
        if self.confirmed:
            return self.style
        if any(e.kind == "kill" for e in compact):
            self.compact_frames += 1
        elif not compact and any(e.kind == "kill" for e in full):
            self.full_frames += 1
        if self.compact_frames >= self.confirm_frames:
            self.style = "compact"
        elif self.full_frames >= self.confirm_frames:
            self.style = "full"
        return self.style
