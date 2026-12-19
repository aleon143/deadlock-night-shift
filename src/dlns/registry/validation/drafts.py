"""Rules for ``drafts.csv``."""

from collections import defaultdict

from dlns.registry.csvio import Row
from dlns.registry.enums import DraftKind, GameStatus
from dlns.registry.issues import Issue, IssueCode, error
from dlns.registry.loader import DRAFTS, GAMES
from dlns.registry.models import Draft
from dlns.registry.validation.context import Context, duplicate_issues

FILE = DRAFTS.filename
MAX_BANS = 3
PICKS_PER_SIDE = 6
SIDES = ("amber", "sapphire")
# A pending_api game may still become counted after its sync, so only these are flagged here.
NEVER_COUNTED_STATUSES = frozenset(
    {GameStatus.FORFEIT, GameStatus.UNAVAILABLE, GameStatus.REJECTED}
)


def check_drafts(ctx: Context) -> list[Issue]:
    """Known matches, one row per hero and per step, and a well-formed draft per match."""
    rows = ctx.registry.drafts
    issues = duplicate_issues(
        rows,
        lambda d: (d.match_id, d.hero_id),
        file=FILE,
        code=IssueCode.DUPLICATE_KEY,
        label="(match_id, hero_id)",
    )
    issues += duplicate_issues(
        rows,
        lambda d: None if d.order is None else (d.match_id, d.order),
        file=FILE,
        code=IssueCode.DUPLICATE_KEY,
        label="(match_id, order)",
    )
    by_match: dict[int, list[Row[Draft]]] = defaultdict(list)
    for row in rows:
        by_match[row.value.match_id].append(row)
    match_ids = {g.match_id for g in ctx.games.values() if g.match_id is not None}
    never_counted = {
        g.match_id
        for g in ctx.games.values()
        if g.match_id is not None and g.status in NEVER_COUNTED_STATUSES
    }
    check_known = GAMES.filename not in ctx.incomplete
    for match_id, group in by_match.items():
        line = group[0].line
        if check_known and match_id not in match_ids:
            message = f"match_id {match_id} is not the match_id of any game in games.csv"
            issues.append(error(IssueCode.UNKNOWN_REFERENCE, FILE, line, message))
        elif check_known and match_id in never_counted:
            message = (
                f"match_id {match_id} is a game that does not count (forfeit, unavailable or "
                "rejected); drafts are for counted games only, rerun tools/fetch_drafts.py"
            )
            issues.append(error(IssueCode.BAD_VALUE, FILE, line, message))
        issues.extend(_shape_issues(match_id, group))
    return issues


def _shape_issues(match_id: int, group: list[Row[Draft]]) -> list[Issue]:
    line = group[0].line
    found: list[str] = []
    bans = {s: 0 for s in SIDES}
    picks = {s: 0 for s in SIDES}
    for row in group:
        counts = bans if row.value.kind is DraftKind.BAN else picks
        counts[row.value.side.value] += 1
    if bans["amber"] != bans["sapphire"] or not 1 <= bans["amber"] <= MAX_BANS:
        found.append(
            f"bans per side must be equal and 1-{MAX_BANS}, got amber {bans['amber']}, "
            f"sapphire {bans['sapphire']}"
        )
    if any(count != PICKS_PER_SIDE for count in picks.values()):
        found.append(
            f"each side needs {PICKS_PER_SIDE} picks, got amber {picks['amber']}, "
            f"sapphire {picks['sapphire']}"
        )
    numbered = sum(row.value.order is not None for row in group)
    if 0 < numbered < len(group):
        found.append("order is numbered on some rows and blank on others; use all or none")
    elif numbered:
        orders = sorted(row.value.order for row in group if row.value.order is not None)
        if orders != list(range(1, len(group) + 1)):
            found.append(f"order must be the steps 1..{len(group)} exactly once each")
    return [
        error(IssueCode.BAD_VALUE, FILE, line, f"match {match_id}: {message}") for message in found
    ]
