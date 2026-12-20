"""Check D38's assumption (nobody dies before `NO_DEATH_BEFORE_S`) against the API.

A match whose kill count is complete only because of that assumption carries an `assumption`
event (`no_death_before`). Once the match is in the archive, its API deaths show whether the
assumption held: a death at or before the floor means the count may have missed it. Every
checked match is marked in the store's `evaluation_results` (eval `no_early_death`, scope the
match key, metric `violated`, label_source api) and a violation is printed.

    uv run python -m dlns_live.eval.no_early_death [--db data/live.sqlite] [--json out.json]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dlns_live.config import DATA_ROOT, writable_path
from dlns_live.engine.engine import NO_DEATH_BEFORE_S

EVAL_ID = "no_early_death"
PLAYERS_PER_SIDE = 6  # DLNS is 6 against 6; all 548 archived matches have 12 players


def check(assumed: bool, payload: dict) -> dict:
    """The assumption against one match payload. A roster short of six players a side, or a
    player without a `death_details` list, makes the payload unusable: no death cannot be
    told apart from no data (Codex week-52 r1 #10)."""
    players = payload.get("players") or []
    if not isinstance(players, list) or not all(isinstance(pl, dict) for pl in players):
        raise ValueError("roster unreadable")
    sides = [sum(1 for pl in players if pl.get("team") == team) for team in (0, 1)]
    if sides != [PLAYERS_PER_SIDE, PLAYERS_PER_SIDE] or len(players) != 2 * PLAYERS_PER_SIDE:
        raise ValueError(f"roster incomplete: {sides[0]} and {sides[1]} players by team")
    # Twelve distinct players: a duplicated row hides a missing one (Codex week-52 r2 G).
    slots = [pl.get("player_slot") for pl in players]
    if None in slots or len(set(slots)) != len(slots):
        raise ValueError("roster has missing or repeated player slots")
    accounts = [pl.get("account_id") for pl in players if pl.get("account_id") is not None]
    if len(set(accounts)) != len(accounts):
        raise ValueError("roster repeats a player")
    times = []
    for pl in players:
        details = pl.get("death_details")
        if not isinstance(details, list):
            raise ValueError(f"player slot {pl.get('player_slot')}: death_details unavailable")
        try:
            times += [int(d["game_time_s"]) for d in details]
        except (KeyError, TypeError, ValueError) as err:
            raise ValueError(f"player slot {pl.get('player_slot')}: bad death record") from err
    first = min(times) if times else None
    return {
        "assumed": assumed,
        "no_death_before_s": NO_DEATH_BEFORE_S,
        "api_first_death_s": first,
        "violated": bool(assumed and first is not None and first <= NO_DEATH_BEFORE_S),
        "label_source": "api",
    }


def check_store(store, load=None) -> list[dict]:
    """Check every stored match that relied on the assumption and has an archived payload."""
    if load is None:
        from dlns_live.tools.labels import load_match as load
    rows = store.conn.execute(
        "SELECT DISTINCT m.match_key, m.match_id FROM events e "
        "JOIN matches m ON m.match_key = e.match_key "
        "WHERE e.type = 'assumption' AND e.subject = 'no_death_before' AND e.status != 'voided' "
        "AND m.match_id IS NOT NULL ORDER BY m.match_key"
    ).fetchall()
    out = []
    for match_key, match_id in rows:
        try:
            payload = load(int(match_id))
        except FileNotFoundError:
            out.append({"match_key": match_key, "match_id": match_id, "status": "not_archived"})
            continue
        try:
            r = check(True, payload) | {"match_key": match_key, "match_id": match_id}
        except ValueError as err:
            # Not a check: nothing is stored as an API result (Codex week-52 r1 #10).
            out.append(
                {
                    "match_key": match_key,
                    "match_id": match_id,
                    "status": "unusable",
                    "reason": str(err),
                }
            )
            continue
        r["status"] = "violated" if r["violated"] else "held"
        store.put_evaluation(
            EVAL_ID, match_key, "violated", float(r["violated"]), 1, "api", details=r
        )
        out.append(r)
    store.commit()
    return out


def main(argv: list[str] | None = None) -> None:
    from dlns_live.db.store import Store

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--db", default=str(DATA_ROOT / "live.sqlite"))
    ap.add_argument("--json", default=None)
    args = ap.parse_args(argv)
    store = Store(args.db)
    results = check_store(store)
    for r in results:
        if r["status"] == "violated":
            print(
                f"VIOLATED {r['match_key']}: API death at {r['api_first_death_s']} s, "
                f"before the {NO_DEATH_BEFORE_S} s floor; its kill count may be short"
            )
    print(
        json.dumps(
            {
                s: sum(r["status"] == s for r in results)
                for s in ("held", "violated", "not_archived", "unusable")
            }
        )
    )
    if args.json:
        writable_path(Path(args.json)).write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
