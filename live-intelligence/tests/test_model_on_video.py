"""The video-vs-API comparison tool (Codex extras r1 #12, #13; r2 #19). label_source = synthetic."""

from types import SimpleNamespace

from dlns_live.eval import model_on_video as mov


class _Pred:
    def __init__(self, p, tier):
        self.p_amber, self.tier = p, tier


class _Model:
    model_version = "fake"

    def __init__(self):
        self.calls = []

    def predict(self, features, max_tier=None):
        self.calls.append((dict(features), max_tier))
        if "video" in features:
            return _Pred(0.7, 1)
        return _Pred(0.6 if max_tier is None else 0.55, 3 if max_tier is None else max_tier)


def _tick(t, features):
    match = SimpleNamespace(match_id=7, assumes_no_early_death=False)
    clock = SimpleNamespace(game_time_s=t)
    return SimpleNamespace(
        match=match, clock=clock, phase="in_game", features=features, video_time_s=t
    )


def _setup(monkeypatch, ticks, ts=600):
    monkeypatch.setattr(mov, "run_engine", lambda scan, **kw: (None, ticks))
    roster = [
        {"player_slot": k, "account_id": 1000 + k, "team": k % 2, "death_details": []}
        for k in range(1, 13)
    ]
    monkeypatch.setattr(mov, "load_match", lambda mid: {"players": roster})
    monkeypatch.setattr(mov, "snapshot_rows", lambda p: [{"game_time_s": ts, "label": 1}])
    monkeypatch.setattr(mov, "normalize_match", lambda p: SimpleNamespace(snapshot_times=[ts]))
    monkeypatch.setattr(mov, "snapshot_indices", lambda n: [0])
    monkeypatch.setattr(mov, "extra_state_at", lambda n, i: {})


def test_a_frame_after_the_snapshot_is_never_used(monkeypatch):
    _setup(monkeypatch, [_tick(601, {"video": 1})])
    row = mov.compare(None, 7, _Model())["rows"][0]
    assert row["p_video"] is None


def test_an_unusable_exact_frame_falls_back_to_an_earlier_usable_one(monkeypatch):
    _setup(monkeypatch, [_tick(599, {"video": 1}), _tick(600, None)])
    row = mov.compare(None, 7, _Model())["rows"][0]
    assert row["offset_s"] == -1 and row["p_video"] == 0.7


def test_the_same_tier_baseline_uses_the_video_tier(monkeypatch):
    _setup(monkeypatch, [_tick(600, {"video": 1})])
    model = _Model()
    row = mov.compare(None, 7, model)["rows"][0]
    assert row["p_api_same_tier"] == 0.55
    api_calls = [tier for feats, tier in model.calls if "video" not in feats]
    assert api_calls == [None, 1] and row["tier_video"] == 1
