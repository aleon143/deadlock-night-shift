"""Step 6 of the plan: the fresh ranked test, read once.

    uv run python -m winprob_lab.dataset ranked --fresh
    uv run python -m winprob_lab.run_fresh

Scores v5 and the final coefficients of every candidate (``models/*.json``, fitted on ranked
games to 2026-12-18), each with its ranked Platt slope from the check window
(``results/dev.json``). Primary: matches of 2026-12-19 to 2026-12-21. The days of the holiday
event (from 2026-12-22) are reported apart (plan 1.8). Writes ``results/fresh.json``.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import pandas as pd

from winprob_lab import evaluate, model
from winprob_lab.dataset import load
from winprob_lab.report import load_candidate
from winprob_lab.run_dev import RESULTS, V5_JSON, ci, prepare_ranked, y_of


def main() -> int:
    dev = json.loads((RESULTS / "dev.json").read_text())
    slopes = dev["ranked_slope_for_fresh"]
    fresh, counts = prepare_ranked(load("ranked_fresh"))
    models = {"B0": model.load_v5(V5_JSON)[0]}
    models |= {name: load_candidate(name)[0] for name in model.CANDIDATES}
    out: dict[str, Any] = {
        "finalist": dev["finalist"]["finalist"],
        "ranked_slopes": slopes,
        "matches": counts,
        "parts": {},
    }
    parts = {"primary_before_event": fresh[~fresh["event"]], "event_days": fresh[fresh["event"]]}
    for part, frame in parts.items():
        frame = frame.reset_index(drop=True)
        y = y_of(frame)
        p = {name: model.sigmoid(slopes[name] * m.score(frame)) for name, m in models.items()}
        start = pd.to_datetime(frame["start_time"], unit="s")
        rows: dict[str, Any] = {
            "matches": int(frame["match_id"].nunique()),
            "rows": len(frame),
            "first_start": str(start.min()),
            "last_start": str(start.max()),
            "models": {},
        }
        for name, prob in p.items():
            rows["models"][name] = {
                "log_loss": ci(frame, prob),
                "metrics": evaluate.metrics(y, prob),
                "minus_B0": evaluate.paired(frame, prob, p["B0"]),
            }
            d = rows["models"][name]
            print(
                f"{part} {name}: {d['log_loss']['mean']:.4f}  minus B0 {d['minus_B0']['mean']:+.4f}"
                f" [{d['minus_B0']['lo']:+.4f}, {d['minus_B0']['hi']:+.4f}]  "
                f"auc {d['metrics']['auc']:.4f} ece {d['metrics']['ece']:.4f} "
                f"slope {d['metrics']['cal_slope']:.3f}"
            )
        rows["by_minute"] = evaluate.by_minute(frame, p)
        out["parts"][part] = rows
    (RESULTS / "fresh.json").write_text(json.dumps(out, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
