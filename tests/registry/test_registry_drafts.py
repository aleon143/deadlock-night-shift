"""``drafts.csv``: optional, typed, unique heroes per match, bans 1-3 per side, six picks."""

from pathlib import Path

from registry_helpers import DATA_REGISTRY, errors, issues_in

from dlns.registry import IssueCode, load_registry
from dlns.registry.loader import DRAFTS, GAMES

HEADER = "match_id,order,side,kind,hero_id\n"


def a_match_id(registry_dir: Path) -> int:
    registry = load_registry(registry_dir)
    return next(r.value.match_id for r in registry.games if r.value.match_id is not None)


def draft_rows(
    match_id: int, *, bans: int = 2, ordered: bool = True, skip_pick: bool = False
) -> list[str]:
    """Rows of a valid draft: ``bans`` bans and six picks per side, heroes 1..N."""
    rows = []
    hero = 0
    step = 0
    for side in ("amber", "sapphire"):
        for kind, count in (("ban", bans), ("pick", 6)):
            for _ in range(count):
                hero += 1
                step += 1
                order = str(step) if ordered else ""
                rows.append(f"{match_id},{order},{side},{kind},{hero}")
    if skip_pick:
        rows.pop()
    return rows


def write_drafts(registry_dir: Path, rows: list[str]) -> None:
    (registry_dir / DRAFTS.filename).write_text(HEADER + "".join(f"{r}\n" for r in rows))


def test_file_is_optional(registry_dir: Path) -> None:
    (registry_dir / DRAFTS.filename).unlink(missing_ok=True)
    assert load_registry(registry_dir).drafts == ()
    assert errors(issues_in(registry_dir)) == []


def test_valid_draft_loads(registry_dir: Path) -> None:
    write_drafts(registry_dir, draft_rows(a_match_id(registry_dir)))
    registry = load_registry(registry_dir)
    assert len(registry.drafts) == 16
    assert errors(issues_in(registry_dir)) == []


def test_unordered_draft_is_valid(registry_dir: Path) -> None:
    write_drafts(registry_dir, draft_rows(a_match_id(registry_dir), ordered=False))
    assert errors(issues_in(registry_dir)) == []


def test_duplicate_match_and_hero(registry_dir: Path) -> None:
    rows = draft_rows(a_match_id(registry_dir))
    rows.append(rows[0])
    write_drafts(registry_dir, rows)
    codes = {i.code for i in errors(issues_in(registry_dir))}
    assert IssueCode.DUPLICATE_KEY in codes


def test_match_must_belong_to_a_game(registry_dir: Path) -> None:
    write_drafts(registry_dir, draft_rows(999999999))
    found = errors(issues_in(registry_dir))
    assert {i.code for i in found} == {IssueCode.UNKNOWN_REFERENCE}
    assert "999999999" in found[0].message


def test_unknown_match_not_reported_when_games_failed_to_load(registry_dir: Path) -> None:
    write_drafts(registry_dir, draft_rows(999999999))
    path = registry_dir / GAMES.filename
    path.write_text(path.read_text().replace("game_key", "key", 1))
    assert IssueCode.UNKNOWN_REFERENCE not in {i.code for i in errors(issues_in(registry_dir))}


def test_bans_must_be_equal_and_one_to_three(registry_dir: Path) -> None:
    match_id = a_match_id(registry_dir)
    rows = draft_rows(match_id)
    rows.pop(0)  # amber loses a ban: 1 vs 2
    write_drafts(registry_dir, rows)
    assert any("ban" in i.message for i in errors(issues_in(registry_dir)))
    write_drafts(registry_dir, draft_rows(match_id, bans=4))
    assert any("ban" in i.message for i in errors(issues_in(registry_dir)))
    write_drafts(registry_dir, draft_rows(match_id, bans=0))
    assert any("ban" in i.message for i in errors(issues_in(registry_dir)))


def test_each_side_needs_six_picks(registry_dir: Path) -> None:
    write_drafts(registry_dir, draft_rows(a_match_id(registry_dir), skip_pick=True))
    assert any("pick" in i.message for i in errors(issues_in(registry_dir)))


def test_order_is_all_or_nothing_per_match(registry_dir: Path) -> None:
    rows = draft_rows(a_match_id(registry_dir))
    first = rows[0].split(",")
    first[1] = ""
    rows[0] = ",".join(first)
    write_drafts(registry_dir, rows)
    assert any("order" in i.message for i in errors(issues_in(registry_dir)))


def test_order_must_be_exactly_one_to_n(registry_dir: Path) -> None:
    match_id = a_match_id(registry_dir)
    missing = draft_rows(match_id)
    missing[5] = missing[5].replace(",6,", ",7,", 1)  # step 6 never occurs, 7 twice
    out_of_range = draft_rows(match_id)
    out_of_range[0] = out_of_range[0].replace(",1,", ",99,", 1)
    for rows in (missing, out_of_range):
        write_drafts(registry_dir, rows)
        assert any("1..16" in i.message for i in errors(issues_in(registry_dir)))
    write_drafts(registry_dir, draft_rows(match_id))
    assert errors(issues_in(registry_dir)) == []


#: Matches that were drafted when the bans shipped; a refresh may add games, never lose these.
HISTORICAL_DRAFTED = frozenset({68622582, 99124970})
HISTORICAL_FLOOR = 454


def test_committed_drafts_are_valid_and_keep_historical_coverage() -> None:
    registry = load_registry(DATA_REGISTRY)
    drafted = {r.value.match_id for r in registry.drafts}
    assert len(drafted) >= HISTORICAL_FLOOR
    assert drafted >= HISTORICAL_DRAFTED
    assert errors(issues_in(DATA_REGISTRY)) == []


def test_an_additional_valid_draft_still_passes(registry_dir: Path) -> None:
    registry = load_registry(registry_dir)
    first, second = [r.value.match_id for r in registry.games if r.value.match_id is not None][:2]
    write_drafts(registry_dir, draft_rows(first) + draft_rows(second))
    assert len({r.value.match_id for r in load_registry(registry_dir).drafts}) == 2
    assert errors(issues_in(registry_dir)) == []


def test_draft_for_a_game_that_does_not_count_is_flagged(registry_dir: Path) -> None:
    match_id = a_match_id(registry_dir)
    path = registry_dir / GAMES.filename
    lines = path.read_text().splitlines(keepends=True)
    header = lines[0].rstrip("\n").split(",")
    out = [lines[0]]
    for line in lines[1:]:
        cells = line.rstrip("\n").split(",")
        if len(cells) == len(header) and cells[header.index("match_id")] == str(match_id):
            cells[header.index("status")] = "rejected"
            line = ",".join(cells) + "\n"
        out.append(line)
    path.write_text("".join(out))
    write_drafts(registry_dir, draft_rows(match_id))
    messages = [i.message for i in errors(issues_in(registry_dir)) if "does not count" in i.message]
    assert len(messages) == 1
