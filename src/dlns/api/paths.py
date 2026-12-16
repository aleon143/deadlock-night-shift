"""Models of ``match_info.match_paths``: per-player position trails, about one sample per second.

Positions are quantized per player: ``x_pos[i]`` is an integer in ``[0, x_resolution]`` that
spans that player's own ``[x_min, x_max]`` world range (same for ``y``). Only the fields the
pipeline needs are modelled; ``health``, ``combat_type`` and ``move_type`` are ignored.
"""

from __future__ import annotations

from pydantic import Field, model_validator

from dlns.api.base import ApiModel


class PlayerPath(ApiModel):
    """Quantized position trail of one player."""

    player_slot: int = Field(ge=1, le=12)
    x_min: float
    y_min: float
    x_max: float
    y_max: float
    x_pos: list[int]
    y_pos: list[int]

    @model_validator(mode="after")
    def _check_aligned(self) -> PlayerPath:
        if len(self.x_pos) != len(self.y_pos):
            raise ValueError("x_pos and y_pos must have the same length")
        return self


class MatchPaths(ApiModel):
    """All position trails of a match plus the quantization parameters."""

    version: int
    interval_s: float = Field(gt=0)
    x_resolution: int = Field(gt=0)
    y_resolution: int = Field(gt=0)
    paths: list[PlayerPath]

    def path_for(self, player_slot: int) -> PlayerPath:
        """Return the trail of ``player_slot``; raise ``KeyError`` if the match has none."""
        for path in self.paths:
            if path.player_slot == player_slot:
                return path
        raise KeyError(f"no path for player slot {player_slot}")

    def world_positions(
        self, player_slot: int, start_s: float = 0.0, end_s: float | None = None
    ) -> list[tuple[float, float]]:
        """Decode a player's trail to world ``(x, y)`` positions in ``[start_s, end_s)``.

        Sample ``i`` is taken at ``i * interval_s`` seconds of game time.
        """
        path = self.path_for(player_slot)
        first = max(0, round(start_s / self.interval_s))
        last = len(path.x_pos) if end_s is None else round(end_s / self.interval_s)
        x_scale = (path.x_max - path.x_min) / self.x_resolution
        y_scale = (path.y_max - path.y_min) / self.y_resolution
        return [
            (path.x_min + qx * x_scale, path.y_min + qy * y_scale)
            for qx, qy in zip(path.x_pos[first:last], path.y_pos[first:last], strict=True)
        ]
