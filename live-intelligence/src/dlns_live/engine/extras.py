"""State from the second-iteration readers (contract 6.3): portraits (hero, respawn
countdown, Rejuvenator glow), kill feed and banners (Mid Boss), draft screen.

The engine owns one `ExtraTracker` per match and resets it with the screen trackers. It turns
per-frame readings into the contract 6.1 context and 6.2 features. As everywhere in the
engine, a value that was not observed is None, never 0.
"""

from __future__ import annotations

from dlns_live.engine.filters import DebouncedFlag, Voter

SCREENS = ("left", "right")
FACTIONS = ("amber", "sapphire")
MIN_CONF = 0.8  # readings below this confidence are ignored
HERO_VOTES = 5  # a slot's hero is stated after this many agreeing readings...
HERO_SHARE = 0.8  # ...that make up this share of its recent readings
RESPAWN_FRESH_S = 3  # a countdown read this long ago is still used, minus the elapsed time
MID_BOSS_SAME_CLAIM_S = 90  # feed lines and banners within this are one claim
FEED_GAP_S = 12  # unobserved feed for this long may hide a Mid Boss line
FEED_KNOWN_FROM_S = 300  # the count is stated only if the feed was watched from this early


class ExtraTracker:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.hero = {s: [Voter(30) for _ in range(6)] for s in SCREENS}
        self.respawn: dict[str, list[tuple[int, int] | None]] = {s: [None] * 6 for s in SCREENS}
        self.rejuv = {s: DebouncedFlag(3, 3) for s in SCREENS}
        self.rejuv_seen_t: dict[str, int | None] = {s: None for s in SCREENS}
        self.mid_boss_claims: list[tuple[str, int]] = []  # (faction, game time)
        self.feed_first_t: int | None = None
        self.feed_last_t: int | None = None
        self.feed_complete = True
        self.draft: dict | None = None

    # --- per frame ---------------------------------------------------------------------------

    def update(self, obs, t: int, screen_of: dict[str, str]) -> list[tuple[str, int]]:
        """Take this frame's readings. `screen_of` maps faction to screen side. Returns Mid
        Boss claims first seen on this frame, as (faction, game time)."""
        if obs.portraits:
            for s in SCREENS:
                rejuv_votes = []
                for i, p in enumerate((obs.portraits.get(s) or [])[:6]):
                    if not p:
                        continue
                    if p.get("hero_id") is not None and p.get("hero_conf", 0) >= MIN_CONF:
                        self.hero[s][i].add(int(p["hero_id"]))
                    if p.get("respawn_s") is not None and p.get("respawn_conf", 0) >= MIN_CONF:
                        self.respawn[s][i] = (int(p["respawn_s"]), t)
                    if p.get("rejuv") is not None and p.get("rejuv_conf", 0) >= MIN_CONF:
                        rejuv_votes.append(bool(p["rejuv"]))
                if rejuv_votes:
                    self.rejuv[s].update(sum(rejuv_votes) * 2 > len(rejuv_votes), t)
                    self.rejuv_seen_t[s] = t

        new: list[tuple[str, int]] = []
        if obs.killfeed is not None or obs.banner is not None:
            if self.feed_first_t is None:
                self.feed_first_t = t
            elif self.feed_last_t is not None and t - self.feed_last_t >= FEED_GAP_S:
                self.feed_complete = False
            self.feed_last_t = max(t, self.feed_last_t or t)
            seen = [
                e.get("killer_faction")
                for e in obs.killfeed or []
                if e.get("kind") == "mid_boss" and e.get("confidence", 0) >= MIN_CONF
            ]
            b = obs.banner
            if (
                b
                and b.get("kind") in ("mid_boss", "rejuvenator")
                and b.get("confidence", 0) >= MIN_CONF
            ):
                seen.append(b.get("faction"))
            for faction in seen:
                if faction not in FACTIONS:
                    continue
                if any(abs(t - ct) < MID_BOSS_SAME_CLAIM_S for _, ct in self.mid_boss_claims):
                    continue
                self.mid_boss_claims.append((faction, t))
                new.append((faction, t))

        if obs.draft and obs.draft.get("picks"):
            self.draft = obs.draft
        return new

    def coverage_break(self) -> None:
        for s in SCREENS:
            self.rejuv[s].break_run()

    # --- derived -----------------------------------------------------------------------------

    def heroes(self, screen: str) -> list[int] | None:
        out = []
        for v in self.hero[screen]:
            lead = v.leader()
            if lead is None or lead[1] < HERO_VOTES or lead[2] < HERO_SHARE:
                return None
            out.append(int(lead[0]))  # type: ignore[call-overload]
        return out

    def dead_s(self, screen: str, dead: list[bool | None], t: int) -> float | None:
        """Respawn seconds still to wait, summed over the dead players of one side. None if
        a dead player's countdown was not read lately or a portrait state is unknown."""
        if any(d is None for d in dead):
            return None
        total = 0.0
        for i, d in enumerate(dead):
            if not d:
                continue
            reading = self.respawn[screen][i]
            if reading is None or not 0 <= t - reading[1] <= RESPAWN_FRESH_S:
                return None
            total += max(reading[0] - (t - reading[1]), 0)
        return total

    def rejuv_active(self, screen: str, t: int) -> float | None:
        seen = self.rejuv_seen_t[screen]
        state = self.rejuv[screen].state
        if seen is None or state is None or t - seen >= FEED_GAP_S:
            return None
        return 1.0 if state else 0.0

    def mid_boss(self, faction: str, t: int) -> float | None:
        known = (
            self.feed_complete
            and self.feed_first_t is not None
            and self.feed_first_t <= FEED_KNOWN_FROM_S
            and self.feed_last_t is not None
            and t - self.feed_last_t < FEED_GAP_S
        )
        if not known:
            return None
        return float(sum(f == faction for f, _ in self.mid_boss_claims))

    def context(self, screen_of: dict[str, str], team_ids: dict) -> dict:
        """Contract 6.1, from what this broadcast showed. Draft screen first, else heroes
        read on the portraits."""
        ctx: dict = {}
        for f in FACTIONS:
            if team_ids.get(f):
                ctx[f"{f}_team"] = team_ids[f]
            picks = (self.draft or {}).get("picks", {}).get(f)
            if picks and all(h is not None for h in picks):
                ctx[f"{f}_heroes"] = list(picks)
            elif screen_of.get(f) and (h := self.heroes(screen_of[f])) is not None:
                ctx[f"{f}_heroes"] = h
            bans = (self.draft or {}).get("bans", {}).get(f)
            if bans and all(h is not None for h in bans):
                ctx[f"{f}_bans"] = list(bans)
        return ctx
