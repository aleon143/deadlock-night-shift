"""Resolve team names as written by a source (any case, any era) to a ``team_id``."""

from collections.abc import Iterable
from datetime import date

from dlns.registry.models import Team, TeamAlias


def normalize_name(name: str) -> str:
    """Case-folded, whitespace-collapsed name: ``"MELEE  Creeps"`` -> ``"melee creeps"``."""
    return " ".join(name.casefold().split())


class TeamResolver:
    """Maps a team id or a date-bounded alias to the team id it means on a given day."""

    def __init__(self, teams: Iterable[Team], aliases: Iterable[TeamAlias]) -> None:
        self._ids = {normalize_name(team.team_id): team.team_id for team in teams}
        self._aliases: dict[str, list[TeamAlias]] = {}
        for alias in aliases:
            self._aliases.setdefault(normalize_name(alias.alias), []).append(alias)

    def is_team(self, team_id: str) -> bool:
        """True if ``team_id`` is listed in teams.csv (exact spelling)."""
        return self._ids.get(team_id) == team_id

    def resolve(self, name: str, on: date) -> str | None:
        """Team id meant by ``name`` on ``on``, or ``None`` if unknown or ambiguous.

        A team id always resolves to itself; otherwise aliases valid on ``on`` are used.
        """
        key = normalize_name(name)
        if key in self._ids:
            return self._ids[key]
        matches = {a.team_id for a in self._aliases.get(key, []) if a.is_valid_on(on)}
        return matches.pop() if len(matches) == 1 else None
