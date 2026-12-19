"""State from the second-iteration readers (contract 6.3): portraits (hero, respawn
countdown, Rejuvenator glow), kill feed and banners (Mid Boss), draft screen.

The engine owns one `ExtraTracker` per match. It turns per-frame readings into the contract
6.1 context and 6.2 features. As everywhere in the engine, a value that was not observed is
None, never 0, and nothing observed at a later game time is used for an earlier one.

Mid Boss (Codex extras r1 #2): the team that kills the Mid Boss is not always the team that
claims its Rejuvenator (match 112691800 has a steal: killed by sapphire, claimed by amber).
A kill line is therefore only a pending event; the count changes on claimant evidence (a
Rejuvenator banner or feed line naming a faction), and stays unknown while a kill is
unresolved or claimant evidence conflicts.
"""

from __future__ import annotations

from dlns_live.engine.filters import DebouncedFlag, Voter

SCREENS = ("left", "right")
FACTIONS = ("amber", "sapphire")
MIN_CONF = 0.8  # readings below this confidence are ignored
HERO_VOTES = 5  # a slot's hero is stated after this many agreeing readings...
HERO_SHARE = 0.8  # ...that make up this share of its recent readings
RESPAWN_FRESH_S = 3  # a countdown read this long ago is still used, minus the elapsed time
GLOW_GAP_S = 12  # glow unread this long: its state is unknown until confirmed again
SAME_CLAIM_S = 90  # evidence within this of a claim belongs to that claim
PENDING_KILL_S = 60  # a kill with no claimant evidence after this stays unresolved
FEED_GAP_S = 12  # feed unread this long may hide a Mid Boss line
FEED_KNOWN_FROM_S = 300  # the count is stated only if the feed was watched from this early
# Rejuvenator credits are drawn as icons under the claiming side's team total for about 180 s
# (178-179 s measured on four expiries; docs/portraits.md), appearing 6-10 s after the kill on
# the API's claiming side in all 8 kills seen. Icons appearing are claimant evidence, and a
# credit box watched without long gaps cannot miss a claim. A gap is kept well under 180 s
# because credits spent on revives end the icons early.
CREDIT_CLAIM_SEP_S = 240  # icons appearing again within this are the same claim
CREDIT_GAP_S = 30  # credit boxes unread this long: a claim may have been missed
REVIVE_COUNTDOWN_S = 4  # a countdown this short on a side holding a credit is a revive
CLAIM_KINDS = ("rejuvenator",)  # banner / feed kinds that name the claiming faction
KILL_KINDS = ("mid_boss",)  # kinds that report the kill (killer, not claimant)


class ExtraTracker:
    def __init__(self) -> None:
        self.reset_screens()
        # Match-wide, faction-keyed: kept through a side flip (Codex extras r1 #5).
        self.claims: list[tuple[str, int]] = []  # (claimant faction, game time)
        self.pending_kills: list[int] = []  # game times of kills not yet tied to a claim
        self.unresolved = False  # a claim that could not be attributed: count unknown
        self.feed_first_t: int | None = None
        self.feed_last_t: int | None = None
        self.feed_complete = True
        self.credit_first_t: int | None = None
        self.credit_last_t: int | None = None
        self.credit_complete = True
        self.draft: dict | None = None

    def reset_screens(self) -> None:
        """Everything read per screen side; reset when the side mapping flips."""
        self.hero = {s: [Voter(30) for _ in range(6)] for s in SCREENS}
        self.respawn: dict[str, list[tuple[int, int] | None]] = {s: [None] * 6 for s in SCREENS}
        self.rejuv = {s: DebouncedFlag(3, 3) for s in SCREENS}
        self.rejuv_seen_t: dict[str, int | None] = {s: None for s in SCREENS}

    # --- per frame ---------------------------------------------------------------------------

    def update(
        self, obs, t: int, faction_of: dict[str, str] | None = None
    ) -> list[tuple[str, int]]:
        """Take this frame's readings. `faction_of` maps screen side to faction. Returns Mid
        Boss claims first seen on this frame, as (claimant faction, game time)."""
        credits_on: list[str] = []
        if obs.portraits:
            credits_on = self._portraits(obs.portraits, t)
        if obs.killfeed is not None:  # an empty list is an observation; None is not
            if self.feed_first_t is None:
                self.feed_first_t = t
            elif self.feed_last_t is not None and t - self.feed_last_t >= FEED_GAP_S:
                self.feed_complete = False
            self.feed_last_t = t if self.feed_last_t is None else max(t, self.feed_last_t)
        # Claim and kill evidence from the feed and from banners alike.
        evidence = [
            (e.get("kind"), e.get("claimant_faction") or e.get("killer_faction"))
            for e in obs.killfeed or []
            if e.get("confidence", 0) >= MIN_CONF
        ]
        b = obs.banner
        if b and b.get("confidence", 0) >= MIN_CONF:
            evidence.append((b.get("kind"), b.get("faction")))
        for screen in credits_on:
            faction = (faction_of or {}).get(screen)
            if any(f == faction and 0 <= t - ct < CREDIT_CLAIM_SEP_S for f, ct in self.claims):
                continue  # the icons of a claim already counted, back after a flicker
            evidence.append(("rejuvenator", faction))
        new: list[tuple[str, int]] = []
        for kind, faction in evidence:
            if kind in KILL_KINDS:
                if not any(abs(t - k) < SAME_CLAIM_S for k in self.pending_kills) and not any(
                    0 <= t - ct < SAME_CLAIM_S for _, ct in self.claims
                ):
                    self.pending_kills.append(t)
            elif kind in CLAIM_KINDS:
                if faction not in FACTIONS:
                    self.unresolved = True  # a claim happened; whose is unknown
                    continue
                near = [f for f, ct in self.claims if abs(t - ct) < SAME_CLAIM_S]
                if near:
                    if any(f != faction for f in near):
                        self.unresolved = True  # two claimants for one Rejuvenator
                    continue
                self.claims.append((faction, t))
                self.pending_kills = [
                    k for k in self.pending_kills if not 0 <= t - k < SAME_CLAIM_S
                ]
                new.append((faction, t))
        if any(t - k >= PENDING_KILL_S for k in self.pending_kills):
            self.unresolved = True
        return new

    def _portraits(self, portraits: dict, t: int) -> list[str]:
        """Returns the screens whose credit icons were just confirmed as appearing."""
        appeared = []
        read_any = False
        for s in SCREENS:
            votes = []
            for i, p in enumerate((portraits.get(s) or [])[:6]):
                if not p:
                    continue
                if p.get("hero_id") is not None and p.get("hero_conf", 0) >= MIN_CONF:
                    self.hero[s][i].add(int(p["hero_id"]))
                if p.get("respawn_s") is not None and p.get("respawn_conf", 0) >= MIN_CONF:
                    self.respawn[s][i] = (int(p["respawn_s"]), t)
                if p.get("rejuv") is not None and p.get("rejuv_conf", 0) >= MIN_CONF:
                    votes.append(bool(p["rejuv"]))
            if not votes:
                continue
            read_any = True
            seen = self.rejuv_seen_t[s]
            if seen is not None and not 0 <= t - seen < GLOW_GAP_S:
                # After a gap (or a clock step back) the old state is not evidence.
                self.rejuv[s].reset()
                self.rejuv_seen_t[s] = None
            value = sum(votes) * 2 > len(votes)
            change = self.rejuv[s].update(value, t)
            if change is not None and change[0] and not change[2]:
                appeared.append(s)  # off -> on; not "on at the first reading ever"
            if self.rejuv[s].state is not None and self.rejuv[s].state == value:
                self.rejuv_seen_t[s] = t  # refreshed only by agreeing readings
        if read_any:
            if self.credit_first_t is None:
                self.credit_first_t = t
            elif self.credit_last_t is not None and t - self.credit_last_t >= CREDIT_GAP_S:
                self.credit_complete = False
            self.credit_last_t = t if self.credit_last_t is None else max(t, self.credit_last_t)
        return appeared

    def coverage_break(self) -> None:
        for s in SCREENS:
            self.rejuv[s].break_run()
            self.respawn[s] = [None] * 6

    # --- derived -----------------------------------------------------------------------------

    def heroes(self, screen: str) -> list[int] | None:
        out = []
        for v in self.hero[screen]:
            lead = v.leader()
            if lead is None or lead[1] < HERO_VOTES or lead[2] < HERO_SHARE:
                return None
            out.append(int(lead[0]))  # type: ignore[call-overload]
        return out if len(set(out)) == 6 else None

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
        if seen is None or state is None or not 0 <= t - seen < GLOW_GAP_S:
            return None
        return 1.0 if state else 0.0

    def mid_boss_known(self, t: int) -> bool:
        """Whether a claim count is a complete statement at game time `t`: no unresolved
        kill or claim, and either the kill feed or the credit boxes watched from early on
        without a long gap."""
        feed = (
            self.feed_complete
            and self.feed_first_t is not None
            and self.feed_first_t <= FEED_KNOWN_FROM_S
            and self.feed_last_t is not None
            and 0 <= t - self.feed_last_t < FEED_GAP_S
        )
        credits = (
            self.credit_complete
            and self.credit_first_t is not None
            and self.credit_first_t <= FEED_KNOWN_FROM_S
            and self.credit_last_t is not None
            and 0 <= t - self.credit_last_t < CREDIT_GAP_S
        )
        return not self.unresolved and not self.pending_kills and (feed or credits)

    def is_revive(self, screen: str, slot: int, t: int) -> bool:
        """A death whose countdown reads at most `REVIVE_COUNTDOWN_S` while the side holds a
        Rejuvenator credit: the credit brings the player back at once. The API does not list
        these as deaths (27 of 33 short countdowns on held-out alive-labelled portraits,
        docs/portraits.md)."""
        reading = self.respawn[screen][slot]
        return (
            reading is not None
            and 0 <= t - reading[1] <= RESPAWN_FRESH_S
            and reading[0] <= REVIVE_COUNTDOWN_S
            and self.rejuv_active(screen, t) == 1.0
        )

    def context(self, screen_of: dict[str, str]) -> dict:
        """Heroes and bans, contract 6.1. Draft screen first, else heroes read on the
        portraits. Team identity is added by the engine, which knows if it is disputed."""
        ctx: dict = {}
        draft = self.draft or {}
        for f in FACTIONS:
            picks = (draft.get("picks") or {}).get(f)
            if picks and all(h is not None for h in picks):
                ctx[f"{f}_heroes"] = list(picks)
            elif screen_of.get(f) and (h := self.heroes(screen_of[f])) is not None:
                ctx[f"{f}_heroes"] = h
            bans = (draft.get("bans") or {}).get(f)
            if bans and all(h is not None for h in bans):
                ctx[f"{f}_bans"] = list(bans)
        return ctx


def valid_draft(draft: dict | None) -> bool:
    """A draft good enough to stand for the next game: confident, six distinct picks a side,
    no hero on both sides (Codex extras r1 #3)."""
    if not draft or draft.get("confidence", 0) < MIN_CONF:
        return False
    picks = draft.get("picks") or {}
    sides = [picks.get(f) for f in FACTIONS]
    if any(not p or len(p) != 6 or any(h is None for h in p) for p in sides):
        return False
    all_picks = [h for p in sides for h in p]  # type: ignore[union-attr]
    return len(set(all_picks)) == 12
