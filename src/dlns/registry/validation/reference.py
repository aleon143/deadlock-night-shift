"""Rules for the lookup tables: events, teams, team aliases, players and patches."""

from itertools import combinations

from dlns.registry.issues import Issue, IssueCode, error
from dlns.registry.loader import EVENTS, PATCHES, PLAYERS, TEAM_ALIASES, TEAMS
from dlns.registry.models import TeamAlias
from dlns.registry.teams import normalize_name
from dlns.registry.validation.context import Context, duplicate_issues


def check_reference_tables(ctx: Context) -> list[Issue]:
    """Unique keys in every lookup table, plus the alias rules."""
    reg = ctx.registry
    issues = [
        *duplicate_issues(
            reg.events,
            lambda e: e.event_id,
            file=EVENTS.filename,
            code=IssueCode.DUPLICATE_KEY,
            label="event_id",
        ),
        *duplicate_issues(
            reg.teams,
            lambda t: t.team_id,
            file=TEAMS.filename,
            code=IssueCode.DUPLICATE_KEY,
            label="team_id",
        ),
        *duplicate_issues(
            reg.players,
            lambda p: p.account_id,
            file=PLAYERS.filename,
            code=IssueCode.DUPLICATE_KEY,
            label="account_id",
        ),
        *duplicate_issues(
            reg.patches,
            lambda p: p.patch_id,
            file=PATCHES.filename,
            code=IssueCode.DUPLICATE_KEY,
            label="patch_id",
        ),
    ]
    issues.extend(check_aliases(ctx))
    return issues


def check_aliases(ctx: Context) -> list[Issue]:
    """Aliases point at known teams, have ordered dates, never overlap, never shadow a team id."""
    file = TEAM_ALIASES.filename
    team_ids = {normalize_name(row.value.team_id): row.value.team_id for row in ctx.registry.teams}
    issues = []
    for row in ctx.registry.team_aliases:
        alias = row.value
        if not ctx.teams.is_team(alias.team_id) and TEAMS.filename not in ctx.incomplete:
            message = f"team_id '{alias.team_id}' is not in teams.csv"
            issues.append(error(IssueCode.UNKNOWN_TEAM, file, row.line, message))
        if alias.valid_from and alias.valid_to and alias.valid_to < alias.valid_from:
            message = "valid_to is before valid_from"
            issues.append(error(IssueCode.BAD_DATE_RANGE, file, row.line, message))
        shadowed = team_ids.get(normalize_name(alias.alias))
        if shadowed is not None and shadowed != alias.team_id:
            message = f"alias '{alias.alias}' is the team_id of another team ('{shadowed}')"
            issues.append(error(IssueCode.ALIAS_SHADOWS_TEAM, file, row.line, message))
    for (_, first), (line, second) in combinations(
        ((row.line, row.value) for row in ctx.registry.team_aliases), 2
    ):
        if _overlap(first, second):
            message = f"alias '{second.alias}' overlaps in time with another row for the same name"
            issues.append(error(IssueCode.ALIAS_OVERLAP, file, line, message))
    return issues


def _overlap(first: TeamAlias, second: TeamAlias) -> bool:
    if normalize_name(first.alias) != normalize_name(second.alias):
        return False
    starts_before_other_ends = (
        first.valid_from is None or second.valid_to is None or first.valid_from <= second.valid_to
    )
    ends_after_other_starts = (
        first.valid_to is None or second.valid_from is None or second.valid_from <= first.valid_to
    )
    return starts_before_other_ends and ends_after_other_starts
