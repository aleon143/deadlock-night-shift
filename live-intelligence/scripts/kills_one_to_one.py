"""Deaths the engine counts as kills, paired one-to-one with the API's deaths.

Runs the engine over a scan (`eval.cv_eval.run_engine`) and pairs every counted death with
an API death of the same side within `--tol` seconds, greedily in time order. Identity-free:
it scores the count the model uses, not who died. `label_source = api`.

    uv run python scripts/kills_one_to_one.py data/scans/dzTBAt8Ec7c 85214988 85225088 85234319
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dlns_live.eval import cv_eval
from dlns_live.eval.no_early_death import check
from dlns_live.tools.labels import load_match

SIDE = {0: "amber", 1: "sapphire"}


def api_deaths(payload: dict) -> list[tuple[int, str]]:
    """(game time, side that died) for every API death. A player without a `death_details`
    list makes the payload unusable: counting them as deathless would shrink the truth."""
    team = {pl["player_slot"]: SIDE[pl["team"]] for pl in payload["players"]}
    out = []
    for pl in payload["players"]:
        details = pl.get("death_details")
        if not isinstance(details, list):
            raise ValueError(f"player slot {pl.get('player_slot')}: death_details unavailable")
        out += [(int(d["game_time_s"]), team[pl["player_slot"]]) for d in details]
    return sorted(out)


def score(ticks, match_id: int, tol: int) -> dict:
    m = next(
        t.match for t in reversed(ticks) if t.match is not None and t.match.match_id == match_id
    )
    payload = load_match(match_id)
    api = api_deaths(payload)
    counted = sorted(
        (e.game_time_s, e.affected_side)
        for e in m.events
        if e.type == "death" and e.status != "voided" and e.evidence.get("counted_as_kill", True)
    )
    used: set[int] = set()
    matched = 0
    for t, side in api:
        j = next(
            (
                j
                for j, (u, s) in enumerate(counted)
                if j not in used and s == side and abs(u - t) <= tol
            ),
            None,
        )
        if j is not None:
            used.add(j)
            matched += 1
    api_kills = {f: sum(1 for _, s in api if s != f) for f in ("amber", "sapphire")}
    return {
        "match_id": match_id,
        "label_source": "api",
        "api_deaths": len(api),
        "counted": len(counted),
        "matched": matched,
        "extra": len(counted) - matched,
        "missed": len(api) - matched,
        "kill_error": sum(abs(m.kills[f] - api_kills[f]) for f in api_kills),
        "kills": dict(m.kills),
        "api_kills": api_kills,
        "no_early_death": check(m.assumes_no_early_death, payload),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scan")
    ap.add_argument("matches", type=int, nargs="+")
    ap.add_argument("--tol", type=int, default=4, help="seconds between paired deaths")
    args = ap.parse_args()
    _, ticks = cv_eval.run_engine(Path(args.scan))
    print(json.dumps([score(ticks, m, args.tol) for m in args.matches]))


if __name__ == "__main__":
    main()
