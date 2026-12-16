"""Resolve source team names to registry team ids, proposing new teams when needed.

Lookups never change anything: a :class:`TeamMatch` describes the rows a new team would
need, and only :meth:`TeamBook.commit` adds them. That way a candidate that ends up as a
conflict leaves no stray team behind.
"""

from dataclasses import dataclass
from datetime import date

from dlns.discover.normalize import slugify
from dlns.registry.models import Team, TeamAlias
from dlns.registry.teams import TeamResolver, normalize_name


@dataclass(frozen=True, slots=True)
class TeamMatch:
    """A resolved name: the team id, plus the rows to add if the name is new."""

    team_id: str
    new_team: Team | None = None
    new_alias: TeamAlias | None = None


@dataclass(frozen=True, slots=True)
class TeamProblem:
    """Why a name could not be resolved; shown to the reviewer as is."""

    reason: str


class TeamBook:
    """The registry's teams and aliases, growing as new names are committed."""

    def __init__(self, teams: list[Team], aliases: list[TeamAlias]) -> None:
        self.teams = teams
        self.aliases = aliases
        self.added_teams: list[Team] = []
        self.added_aliases: list[TeamAlias] = []
        self._resolver = TeamResolver(teams, aliases)

    def lookup(self, name: str, day: date) -> TeamMatch | TeamProblem:
        """Team meant by ``name`` on ``day``.

        Order: a team id or an alias valid on ``day``; then a team whose id is the name's
        slug; then a new team. A name that is an alias only on *other* days is a problem
        for a person: it may be a rename we have dated wrongly, or a different team.
        """
        resolved = self._resolver.resolve(name, day)
        if resolved is not None:
            return TeamMatch(resolved)
        key = normalize_name(name)
        other_days = sorted({a.team_id for a in self.aliases if normalize_name(a.alias) == key})
        if other_days:
            listed = ", ".join(other_days)
            return TeamProblem(
                f"team name '{name}' is an alias of {listed}, but not on {day}: "
                "check the alias dates in team_aliases.csv"
            )
        slug = slugify(name)
        if not slug:
            return TeamProblem(f"team name '{name}' has no letters or digits to build an id from")
        alias = TeamAlias(alias=name.strip(), team_id=slug)
        if self._resolver.is_team(slug):
            return TeamMatch(slug, new_alias=alias)
        return TeamMatch(
            slug, new_team=Team(team_id=slug, display_name=name.strip()), new_alias=alias
        )

    def commit(self, match: TeamMatch) -> None:
        """Add the rows a lookup proposed (a no-op for known names and repeated commits)."""
        changed = False
        if match.new_team is not None and not self._resolver.is_team(match.team_id):
            self.teams.append(match.new_team)
            self.added_teams.append(match.new_team)
            changed = True
        if match.new_alias is not None and not self._has_alias(match.new_alias.alias):
            self.aliases.append(match.new_alias)
            self.added_aliases.append(match.new_alias)
            changed = True
        if changed:
            self._resolver = TeamResolver(self.teams, self.aliases)

    def _has_alias(self, name: str) -> bool:
        key = normalize_name(name)
        return any(normalize_name(alias.alias) == key for alias in self.aliases)
