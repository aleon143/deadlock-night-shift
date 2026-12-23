"""Mid Boss claims read off the broadcast against the API's `mid_boss` entries
(label_source = api): for each API claim, whether the engine recorded a claim for the same
side and how late; plus claims the API does not have. Two delays are reported: `delay_s` from
the API kill to the claim's own evidence time, and `decided_delay_s` to the game time at which
the engine decided it, which is what a live viewer waits (Codex extras r2 #11).

    uv run python -m dlns_live.eval.mid_boss_eval data/scans/qp0mpcj7qYs --match 109111762
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from dlns_live.eval.cv_eval import run_engine
from dlns_live.tools.labels import load_match

MATCH_WINDOW_S = 60  # a broadcast claim this long after the API kill time is that claim


def evaluate(scan_dir: Path, match_id: int) -> dict:
    engine, ticks = run_engine(scan_dir)
    matches = {id(t.match): t.match for t in ticks if t.match is not None}
    m = next((x for x in matches.values() if x.match_id == match_id), None)
    if m is None:
        return {"match_id": match_id, "error": "match not identified in this scan"}
    decided_at: dict[str, int | None] = {}
    last_t: int | None = None
    for tk in ticks:
        if tk.clock.game_time_s is not None and tk.match is m:
            last_t = tk.clock.game_time_s
        for e in tk.new_events:
            if e.type == "mid_boss":
                decided_at[e.event_id] = last_t
    events = [
        e
        for e in m.events
        if e.type == "mid_boss" and e.status != "voided" and e.game_time_s is not None
    ]
    seen = [(e.side, e.game_time_s) for e in events]
    decided = [decided_at.get(e.event_id) for e in events]
    api = [
        ({0: "amber", 1: "sapphire"}.get(x.get("team_claimed")), int(x["destroyed_time_s"]))
        for x in load_match(match_id).get("mid_boss") or []
    ]
    rows, used = [], set()
    for side, at in api:
        hit = next(
            (j for j, (s, t) in enumerate(seen) if j not in used and 0 <= t - at <= MATCH_WINDOW_S),
            None,
        )
        if hit is not None:
            used.add(hit)
        rows.append(
            {
                "api_side": side,
                "api_time_s": at,
                "detected": hit is not None,
                "side_right": hit is not None and seen[hit][0] == side,
                "delay_s": seen[hit][1] - at if hit is not None else None,
                "decided_delay_s": (
                    decided[hit] - at if hit is not None and decided[hit] is not None else None
                ),
            }
        )
    return {
        "match_id": match_id,
        "label_source": "api",
        "api_claims": len(api),
        "detected": sum(r["detected"] for r in rows),
        "side_right": sum(r["side_right"] for r in rows),
        "extra": [seen[j] for j in range(len(seen)) if j not in used],
        "rows": rows,
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scan")
    ap.add_argument("--match", type=int, required=True)
    args = ap.parse_args(argv)
    print(json.dumps(evaluate(Path(args.scan), args.match), indent=1))


if __name__ == "__main__":
    main()
