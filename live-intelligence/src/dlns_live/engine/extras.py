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

from numbers import Integral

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
# (178-179 s measured on four expiries; docs/readers/portraits.md), appearing 6-10 s after the kill
# on the API's claiming side in all 8 kills seen. Icons appearing are claimant evidence, and a
# credit box watched without long gaps cannot miss a claim. A gap is kept well under 180 s
# because credits spent on revives end the icons early.
CREDIT_CLAIM_SEP_S = 240  # icons appearing again within this are the same claim
CREDIT_GAP_S = 30  # credit boxes unread this long: a claim may have been missed
REVIVE_COUNTDOWN_S = 4  # a countdown this short on a side holding a credit is a revive
# A countdown that ticks down with the game clock over two readings shows a dead player even
# when the portrait classifier is unsure (week 40: dead portraits at 0.1-0.5 while the timer
# reads 15, 13, 12, 11). Readings more than COUNTDOWN_PAIR_S apart are not paired; the drop
# must be at least 1 and match the game time between them within COUNTDOWN_TOL_S; the latest
# consistent reading stays evidence for COUNTDOWN_FRESH_S.
COUNTDOWN_PAIR_S = 4
COUNTDOWN_TOL_S = 1
COUNTDOWN_FRESH_S = 2
# The revive spends the credit, so its icons may already be gone when the countdown is read
# (112691800 at 1013: icons at 1012, countdown 3-2-1 with no icons). Icons seen this recently
# still count as held (Codex extras r2 #5).
REVIVE_CREDIT_LOOKBACK_S = 8
# Kill feed (docs/readers/killfeed.md): a Mid Boss kill is a line of kind "mid_boss", detail
# "killed", in the killing side's colour; the claim is one "rejuv_claimed" line per player of the
# claiming side. Lines stay 5-9 s, so each frame showing one is a vote.
FEED_VOTE_S = 15  # claim lines are counted for this long, then the majority decides
# On the four games, a real kill line shows on 7-8 consecutive frames at 1 fps and real claim
# lines on 8 or more (several lines a frame); misread lines show on a single frame.
KILL_MIN_FRAMES = 3  # a kill line seen on fewer frames than this is ignored
CLAIM_MIN_FRAMES = 4  # claim lines on fewer distinct frames than this decide nothing
KILL_FRAMES_WITHIN_S = 6
# Kill lines as a second witness of deaths (D33): lines are followed across frames by the
# kill feed's own tracker (position and panel width, never the hero reading, which flickers
# and repeats), and a line voted "kill" on at least FEED_KILL_FRAMES frames is one kill, timed
# by its first frame. The same minimum as the feed evaluation (docs/readers/killfeed.md).
FEED_KILL_FRAMES = 2
# The tracker joins kill lines of the same sides that stack one after another into one long
# event (one of 21 frames covered deaths at 1398 and 1406 s in 112714806). A line stays 5-9 s,
# so an event can witness one death per FEED_LINE_S it was on screen.
FEED_LINE_S = 9
FEED_LINE_S_COMPACT = 6  # compact-style lines (week 40) stay 4-5 s (53 kill lines, 85214988)
CLOCK_JITTER_S = 2  # the accepted clock may step back this much; coverage still holds
# A claim from credit icons waits this long: the other side's icons appearing in that time
# make ownership unknown (109111762 at 2 fps: both boxes lit at 1893.5, Codex extras r3 on r2
# #10).
CREDIT_HOLD_S = 10


# Compact capture lines (D46) form a session that ends once none has shown for this long; the
# session is then decided alone by its last capture (lines stay 4-5 s; Codex late r8 #5).
CAPTURE_QUIET_S = 10


def _capture_arrival(votes: list[tuple]) -> tuple[str, float] | None:
    """The newest capture in a session of compact capture lines, as (side, frame time). Votes
    are (side, frame time) or (side, frame time, line top). New lines join the feed at the
    bottom (weeks 40, 52, 57), so a capture arrives on a frame whose bottom-most line is lower
    than on the frame before, of the other side, or where there are more lines than before
    (a line replacing an expired one of the same side counts: Codex late r8 #7). Only sides
    with lines on at least `CLAIM_MIN_FRAMES` frames count, so a line misread on a frame or
    two decides nothing; None if no side qualifies (D46)."""
    frames: dict[float, list[tuple[str, float]]] = {}
    for i, v in enumerate(votes):
        f, vt = v[0], v[1]
        y = v[2] if len(v) > 2 and v[2] is not None else float(i)  # else in reading order
        if f in FACTIONS:
            frames.setdefault(vt, []).append((f, y))
    seen = {f: sum(1 for c in frames.values() if any(g == f for g, _ in c)) for f in FACTIONS}
    sides = {f for f in FACTIONS if seen[f] >= CLAIM_MIN_FRAMES}
    if not sides:
        return None
    last: tuple[str, float] | None = None
    prev: tuple[int, str, float] | None = None  # (lines, bottom side, bottom top)
    for vt in sorted(frames):
        lines = [(f, y) for f, y in frames[vt] if f in sides]
        if not lines:
            continue
        side, y = max(lines, key=lambda ly: ly[1])
        if prev is None or len(lines) > prev[0] or side != prev[1] or y > prev[2]:
            last = (side, vt)
        prev = (len(lines), side, y)
    return last


def _last_capturer(votes: list[tuple]) -> str | None:
    """The side of the newest capture (`_capture_arrival`), or None."""
    a = _capture_arrival(votes)
    return a[0] if a else None


class ExtraTracker:
    def __init__(self) -> None:
        self.reset_screens()
        # Match-wide, faction-keyed: kept through a side flip (Codex extras r1 #5).
        self.claims: list[tuple[str, int]] = []  # (claimant faction, game time)
        self.pending_kills: list[int] = []  # game times of kills not yet tied to a claim
        self.unresolved = False  # a claim that could not be attributed: count unknown
        self.claim_votes: list[tuple[str | None, int]] = []  # feed claim lines being counted
        self.claim_votes_done: list[tuple[str | None, int]] = []
        # The compact feed's capture lines of the session being watched (D46). They are
        # decided apart from the majority vote of banners and full-style claim lines, by the
        # last capture alone (Codex late r8 #4).
        self.capture_votes: list[tuple[str | None, int, float | None]] = []
        self.pending_credits: list[tuple[str | None, int]] = []  # icons waiting out the hold
        from dlns_live.vision.killfeed import FeedTracker

        self.feed_tracker = FeedTracker()
        self.kill_sightings: list[int] = []  # frames showing a kill line, not yet a kill
        self.feed_first_t: int | None = None
        self.feed_last_t: int | None = None
        self.feed_complete = True
        # Compact-style lines seen (week 40): that style never classifies Mid Boss lines, so
        # the feed then says nothing about claims (Codex week40 r1 #2).
        self.feed_compact = False
        # Credit-box coverage per faction (Codex extras r2 #7): the count is stated from the
        # credits only if both sides' boxes were watched.
        self.credit_first_t: dict[str, int | None] = {f: None for f in FACTIONS}
        self.credit_last_t: dict[str, int | None] = {f: None for f in FACTIONS}
        self.credit_complete = {f: True for f in FACTIONS}
        self.draft: dict | None = None

    def reset_screens(self) -> None:
        """Everything read per screen side; reset when the side mapping flips."""
        self.hero = {s: [Voter(30) for _ in range(6)] for s in SCREENS}
        self.respawn: dict[str, list[tuple[int, int] | None]] = {s: [None] * 6 for s in SCREENS}
        # Latest reading that agreed with the one before it (value, game time), per portrait.
        self.countdown_ok: dict[str, list[tuple[int, int] | None]] = {
            s: [None] * 6 for s in SCREENS
        }
        # Projected respawn (game time) of the last death counted per portrait, from its
        # countdown; a countdown that ends there is the same death read again.
        self.episode_end: dict[str, list[int | None]] = {s: [None] * 6 for s in SCREENS}
        self.rejuv = {s: DebouncedFlag(3, 3) for s in SCREENS}
        self.rejuv_seen_t: dict[str, int | None] = {s: None for s in SCREENS}
        self.rejuv_vote_t: dict[str, int | None] = {s: None for s in SCREENS}  # any reading
        self.credit_on_t: dict[str, int | None] = {s: None for s in SCREENS}  # icons last seen

    # --- per frame ---------------------------------------------------------------------------

    def update(
        self, obs, t: int, faction_of: dict[str, str] | None = None
    ) -> list[tuple[str, int]]:
        """Take this frame's readings. `faction_of` maps screen side to faction. Returns Mid
        Boss claims first seen on this frame, as (claimant faction, game time)."""
        # A clock step back: only evidence dated after this frame is dropped; earlier votes
        # and held credits still stand (Codex extras r3 #1).
        self.claim_votes = [v for v in self.claim_votes if v[1] <= t]
        self.capture_votes = [v for v in self.capture_votes if v[1] <= t]
        self.pending_credits = [c for c in self.pending_credits if c[1] <= t]
        # A capture session whose lines have stopped is decided before this frame's lines join
        # (Codex late r8 #5: a stray line or an old session never joins a later one).
        captured: list[tuple[str | None, int]] = []
        if self.capture_votes and t - max(v[1] for v in self.capture_votes) >= CAPTURE_QUIET_S:
            arrival = _capture_arrival(self.capture_votes)
            self.capture_votes = []
            if arrival is not None:
                captured.append((arrival[0], int(arrival[1])))
        credits_on: list[str] = []
        if obs.portraits:
            credits_on = self._portraits(obs.portraits, t, faction_of or {})
        if obs.killfeed is not None:  # an empty list is an observation; None is not
            if self.feed_first_t is None:
                self.feed_first_t = t
            elif self.feed_last_t is not None and t - self.feed_last_t >= FEED_GAP_S:
                self.feed_complete = False
            self.feed_last_t = t if self.feed_last_t is None else max(t, self.feed_last_t)
        self._feed_kill_lines(obs.killfeed, t)
        kill_seen = False
        for e in obs.killfeed or []:
            if e.get("kind") != "mid_boss" or e.get("confidence", 0) < MIN_CONF:
                continue
            if e.get("detail") == "killed":
                kill_seen = True
            elif e.get("detail") == "rejuv_claimed":
                fp = e.get("fingerprint") or ()
                if len(fp) > 8 and fp[8] == "compact":
                    box = e.get("box")
                    self.capture_votes.append((e.get("killer_faction"), t, box[1] if box else None))
                else:
                    self.claim_votes.append((e.get("killer_faction"), t))
        b = obs.banner  # this broadcast shows none; kept for layouts that do
        if b and b.get("confidence", 0) >= MIN_CONF:
            if b.get("kind") == "mid_boss":
                kill_seen = True
            elif b.get("kind") == "rejuvenator":
                self.claim_votes.append((b.get("faction"), t))
        if kill_seen:
            self.kill_sightings = [
                k for k in self.kill_sightings if 0 <= t - k <= KILL_FRAMES_WITHIN_S
            ]
            self.kill_sightings.append(t)
            recent_claim = any(0 <= t - ct < SAME_CLAIM_S for _, ct in self.claims)
            near_kill = any(abs(t - k) < SAME_CLAIM_S for k in self.pending_kills)
            if len(self.kill_sightings) >= KILL_MIN_FRAMES and not recent_claim and not near_kill:
                self.pending_kills.append(self.kill_sightings[0])

        decided: list[tuple[str | None, int]] = []
        # Credit icons appearing: held for CREDIT_HOLD_S, then a claim unless the other side's
        # icons also appeared meanwhile.
        for screen in credits_on:
            faction = (faction_of or {}).get(screen)
            if any(f == faction and 0 <= t - ct < CREDIT_CLAIM_SEP_S for f, ct in self.claims):
                continue  # the icons of a claim already counted, back after a flicker
            self.pending_credits.append((faction, t))
        if captured:
            # The last capture names the holder; the first holder's icons are not a claim.
            self.pending_credits = []
        held = {f for f, _ in self.pending_credits}
        if len(held) > 1:
            self.unresolved = True  # both sides' icons appeared together: whose is unknown
            self.pending_credits = []
        elif self.pending_credits and self.capture_votes:
            # Capture lines are being watched: they name the capturers, the icons only the
            # first holder, so the icons wait for the session (D46: week 57, the Rejuvenator
            # changed hands while the first side's icons showed). Banners and full-style claim
            # lines do not hold the icons (Codex late r8 #8).
            pass
        elif self.pending_credits and t - self.pending_credits[0][1] >= CREDIT_HOLD_S:
            decided.append(self.pending_credits[0])
            self.pending_credits = []
        # Feed claim lines: majority once the voting window has passed.
        if self.claim_votes and t - self.claim_votes[0][1] >= FEED_VOTE_S:
            # Only the window's own lines vote; later ones (after a gap, or this frame's) open
            # the next window (Codex late r8 #5).
            start = self.claim_votes[0][1]
            window = [v for v in self.claim_votes if v[1] - start < FEED_VOTE_S]
            self.claim_votes = [v for v in self.claim_votes if v[1] - start >= FEED_VOTE_S]
            counts = {f: sum(v == f for v, _ in window) for f in FACTIONS}
            unreadable = sum(v not in FACTIONS for v, _ in window)
            self.claim_votes_done = window
            top = max(FACTIONS, key=lambda f: counts[f])
            if len({vt for _, vt in window}) < CLAIM_MIN_FRAMES:
                pass  # a stray line: no claim, and no doubt either
            elif len({vt for v, vt in window if v == top}) >= CLAIM_MIN_FRAMES and counts[
                top
            ] > max(counts[other_f(top)], unreadable):
                # Timed by the winner's own first line, not a stray line of the other side
                # (Codex extras r2 #11).
                votes = self.claim_votes_done
                decided.append((top, min(vt for v, vt in votes if v == top)))
            else:
                # A claim was shown, but no side on enough frames of its own (Codex late r8
                # #5: three frames of one side and two of the other decided before).
                self.unresolved = True

        decided += captured
        new: list[tuple[str, int]] = []
        if len({f for f, _ in decided if f in FACTIONS}) > 1:
            # Both sides' evidence on one frame: ownership unknown, nothing is committed
            # (Codex extras r2 #10).
            self.unresolved = True
            decided = []
        for faction, ct in decided:
            if faction not in FACTIONS:
                self.unresolved = True  # a claim happened; whose is unknown
                continue
            near = [f for f, c in self.claims if abs(ct - c) < SAME_CLAIM_S]
            if near:
                if any(f != faction for f in near):
                    self.unresolved = True  # two claimants for one Rejuvenator
                continue
            self.claims.append((faction, ct))
            self.pending_kills = [k for k in self.pending_kills if not 0 <= ct - k < SAME_CLAIM_S]
            new.append((faction, ct))
        if any(t - k >= PENDING_KILL_S for k in self.pending_kills):
            self.unresolved = True
        return new

    def _feed_kill_lines(self, killfeed: list | None, t: int) -> None:
        from dlns_live.vision.killfeed import FeedEntry, is_compact

        if killfeed is None:
            return
        entries = []
        for e in killfeed:
            try:
                d = dict(e)
                for k in ("box", "killer_icon", "victim_icon", "fingerprint"):
                    if d.get(k) is not None:
                        d[k] = tuple(d[k])
                entry = FeedEntry(**d)
            except TypeError:
                continue  # an entry from an older reader without line geometry
            if not _trackable(entry):
                continue  # the tracker cannot follow it; its claim data is still read
            if is_compact(entry):
                self.feed_compact = True
            entries.append(entry)
        self.feed_tracker.update(float(t), entries)
        # Keep the closed list short: a witness is never looked for this far back.
        self.feed_tracker.closed = [
            ev for ev in self.feed_tracker.closed if t - ev.last_seen <= 120
        ]

    def feed_watching(self, t: int) -> bool:
        """The kill feed is being read now, so a death without a kill line is suspect."""
        return self.feed_last_t is not None and -CLOCK_JITTER_S <= t - self.feed_last_t < FEED_GAP_S

    def take_feed_witness(
        self, faction: str, t: int, lo: int, hi: int, fresh_only: bool = False
    ) -> int | None:
        """The closest kill line of a `faction` victim within [t+lo, t+hi] with witness capacity
        left; its use is recorded. Returns the time the death should take from it (its start
        for its first death, `t` itself otherwise), or None. With `fresh_only`, only a line
        that has witnessed nothing yet: the capacity a long-lived line gains on screen is a
        guess about merged lines, too weak to override a revive (Codex week-52 r1 #1)."""
        best = None
        for ev in self.feed_tracker.closed + self.feed_tracker.open:
            line_s = FEED_LINE_S_COMPACT if ev.compact else FEED_LINE_S
            capacity = 1 if fresh_only else 1 + int((ev.last_seen - ev.first_seen) // line_s)
            ok = (
                ev.witnessed < capacity
                and ev.confirmed("kill", FEED_KILL_FRAMES)
                and ev.victim_faction == faction
                and lo <= ev.first_seen - t <= hi
            )
            if ok and (best is None or abs(ev.first_seen - t) < abs(best.first_seen - t)):
                best = ev
        if best is None:
            return None
        # Only the first death an event witnesses can take its start time; later ones keep
        # their own (the event's start belongs to the first line).
        return self.use_line(best, not best.fresh_used, t)

    def feed_units(
        self,
        faction: str,
        t: int,
        lo: int,
        hi: int,
        fresh_only: bool = False,
        after: float | None = None,
    ):
        """Unused witness capacity of the confirmed kill lines of a `faction` victim that
        start within [t+lo, t+hi]: (event, start offset from `t`, fresh) once per unit left,
        the event's own line (`fresh`) first, then the capacity its time on screen suggests.
        With `fresh_only` (a revive), only the own line of an event nothing has used (Codex
        week-52 r1 #1). A line starting at or before `after` is never a witness: no death can
        happen then (D38, Codex week-52 r3 #4). An event a revive used gives nothing else."""
        out = []
        for ev in self.feed_tracker.closed + self.feed_tracker.open:
            if not (
                ev.confirmed("kill", FEED_KILL_FRAMES)
                and ev.victim_faction == faction
                and lo <= ev.first_seen - t <= hi
                and (after is None or ev.first_seen > after)
                and not ev.revive_used
            ):
                continue
            off = ev.first_seen - t
            if fresh_only:
                if ev.witnessed == 0:
                    out.append((ev, off, True))
                continue
            line_s = FEED_LINE_S_COMPACT if ev.compact else FEED_LINE_S
            capacity = 1 + int((ev.last_seen - ev.first_seen) // line_s)
            if not ev.fresh_used:
                out.append((ev, off, True))
            spare_used = ev.witnessed - int(ev.fresh_used)
            out += [(ev, off, False)] * max(0, capacity - 1 - spare_used)
        return out

    def pending_lines(self, faction: str, after: float | None = None) -> list[float]:
        """Start times of the lines of a `faction` victim on screen now that have been read as
        a kill but are not confirmed yet: a death deciding now could lose its best line to
        a decision taken one frame early (Codex week-52 r3 #2)."""
        return [
            ev.first_seen
            for ev in self.feed_tracker.open
            if ev.victim_faction == faction
            and ev.kind_frames.get("kill", 0) >= 1
            and not ev.confirmed("kill", FEED_KILL_FRAMES)
            and (after is None or ev.first_seen > after)
        ]

    @staticmethod
    def use_line(ev, fresh: bool, t: int, revive: bool = False) -> int:
        """Record one witness use of line event `ev` by a death at `t`: its own line
        (`fresh`), whose start that death takes, or one unit of the capacity its time on
        screen suggests, which keeps `t` (Codex week-52 r3 #1: the unit chosen is the unit
        used, whatever order the deaths are decided in)."""
        ev.witnessed += 1
        ev.revive_used = ev.revive_used or revive
        if fresh:
            ev.fresh_used = True
            return int(ev.first_seen)
        return t

    def _portraits(self, portraits: dict, t: int, faction_of: dict[str, str]) -> list[str]:
        """Returns the screens whose credit icons were just confirmed as appearing."""
        appeared = []
        for s in SCREENS:
            votes = []
            for i, p in enumerate((portraits.get(s) or [])[:6]):
                if not p:
                    continue
                if p.get("hero_id") is not None and p.get("hero_conf", 0) >= MIN_CONF:
                    self.hero[s][i].add(int(p["hero_id"]))
                if p.get("respawn_s") is not None and p.get("respawn_conf", 0) >= MIN_CONF:
                    value = int(p["respawn_s"])
                    prev = self.respawn[s][i]
                    if prev is not None and 1 <= t - prev[1] <= COUNTDOWN_PAIR_S:
                        drop = prev[0] - value
                        # It must move: the same number twice is a still shape, not a timer
                        # (a 5 read twice at 80 s of 112691800, nobody dead).
                        if drop >= 1 and abs(drop - (t - prev[1])) <= COUNTDOWN_TOL_S:
                            self.countdown_ok[s][i] = (value, t)
                    if value <= 0:
                        # The timer has run out: an earlier reading no longer shows a dead
                        # player (Codex week-40 r1 #3).
                        self.countdown_ok[s][i] = None
                    self.respawn[s][i] = (value, t)
                if p.get("rejuv") is not None and p.get("rejuv_conf", 0) >= MIN_CONF:
                    votes.append(bool(p["rejuv"]))
            if not votes:
                continue
            seen = self.rejuv_seen_t[s]
            if seen is not None and not 0 <= t - seen < GLOW_GAP_S:
                # After a gap (or a clock step back) the old state is not evidence.
                self.rejuv[s].reset()
                self.rejuv_seen_t[s] = None
            last_vote = self.rejuv_vote_t[s]
            if last_vote is not None and not 0 <= t - last_vote < GLOW_GAP_S:
                # An unfinished run does not continue across a gap or a clock step back
                # (Codex extras r2 #8).
                self.rejuv[s].break_run()
            self.rejuv_vote_t[s] = t
            value = sum(votes) * 2 > len(votes)
            change = self.rejuv[s].update(value, t)
            if value and self.rejuv[s].state:
                self.credit_on_t[s] = t  # confirmed icons only (Codex extras r3 #2)
            faction = faction_of.get(s)
            if change is not None and change[0]:
                if not change[2]:
                    appeared.append(s)  # off -> on
                elif faction is not None and not any(
                    f == faction and 0 <= t - ct < CREDIT_CLAIM_SEP_S for f, ct in self.claims
                ):
                    # On at the first reading after a reset, with no claim on record: a claim
                    # happened unseen. The count is unknown whatever the feed showed (Codex
                    # extras r2 #7, r3).
                    self.credit_complete[faction] = False
                    self.unresolved = True
            if self.rejuv[s].state is not None and self.rejuv[s].state == value:
                self.rejuv_seen_t[s] = t  # refreshed only by agreeing readings
            if faction is not None:
                first, last = self.credit_first_t[faction], self.credit_last_t[faction]
                if first is None:
                    self.credit_first_t[faction] = t
                elif last is not None and t - last >= CREDIT_GAP_S:
                    self.credit_complete[faction] = False
                self.credit_last_t[faction] = t if last is None else max(t, last)
        return appeared

    def coverage_break(self) -> None:
        for s in SCREENS:
            self.rejuv[s].break_run()
            self.respawn[s] = [None] * 6
            self.countdown_ok[s] = [None] * 6
            # The projected respawn of a death already counted stays: a countdown read again
            # after the break is that death, not a second one (Codex week-52 r1 #5).
        # Witness boundary (Codex week-40 r1 #9): a kill line seen before the break cannot
        # witness a death found after it. The engine settles deaths waiting for a line first.
        self.feed_tracker.open = []
        self.feed_tracker.closed = []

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

    def countdown_dead(self, screen: str, slot: int, t: int) -> bool:
        """The portrait shows a respawn countdown that has ticked with the game clock."""
        ok = self.countdown_ok[screen][slot]
        return ok is not None and 0 <= t - ok[1] <= COUNTDOWN_FRESH_S and ok[0] - (t - ok[1]) > 0

    def countdown_end(self, screen: str, slot: int, t: int) -> int | None:
        """Game time the countdown in evidence now runs out at, or None."""
        ok = self.countdown_ok[screen][slot]
        if ok is None or not 0 <= t - ok[1] <= COUNTDOWN_FRESH_S:
            return None
        return ok[1] + ok[0]

    def note_dead(self, screen: str, slot: int, t: int, new: bool = False) -> None:
        """The engine holds this portrait dead (`new`: a death it has just counted). The
        death's projected respawn comes from its countdown, as soon as one is read."""
        end = self.countdown_end(screen, slot, t)
        if new or end is not None:
            self.episode_end[screen][slot] = end

    def continues_death(self, screen: str, slot: int, t: int) -> bool:
        """A countdown that ends where the last counted death of this portrait ends, read
        before then: the same respawn seen again after its evidence lapsed (Codex week-40
        r1 #3), not a second death."""
        end, now = self.episode_end[screen][slot], self.countdown_end(screen, slot, t)
        if end is None or now is None:
            return False
        return t < end and abs(now - end) <= 2 * COUNTDOWN_TOL_S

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
            and not self.feed_compact
            and self.feed_first_t is not None
            and self.feed_first_t <= FEED_KNOWN_FROM_S
            and self.feed_last_t is not None
            and -CLOCK_JITTER_S <= t - self.feed_last_t < FEED_GAP_S
        )
        credits = all(
            self.credit_complete[f]
            and (first := self.credit_first_t[f]) is not None
            and first <= FEED_KNOWN_FROM_S
            and (last := self.credit_last_t[f]) is not None
            and -CLOCK_JITTER_S <= t - last < CREDIT_GAP_S
            for f in FACTIONS
        )
        # Claim lines still being counted may become a claim (Codex extras r2 #11).
        pending = (
            bool(self.claim_votes)
            or bool(self.capture_votes)
            or bool(self.pending_kills)
            or bool(self.pending_credits)
        )
        return not self.unresolved and not pending and (feed or credits)

    def is_revive(self, screen: str, slot: int, t: int) -> bool:
        """A death whose countdown reads at most `REVIVE_COUNTDOWN_S` while the side holds a
        Rejuvenator credit: the credit brings the player back at once. The API does not list
        these as deaths (27 of 33 short countdowns on held-out alive-labelled portraits,
        docs/readers/portraits.md)."""
        reading = self.respawn[screen][slot]
        on_t = self.credit_on_t[screen]
        held = self.rejuv_active(screen, t) == 1.0 or (
            on_t is not None and 0 <= t - on_t <= REVIVE_CREDIT_LOOKBACK_S
        )
        return (
            reading is not None
            and 0 <= t - reading[1] <= RESPAWN_FRESH_S
            and reading[0] <= REVIVE_COUNTDOWN_S
            and held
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
        lineups = [ctx.get(f"{f}_heroes") or [] for f in FACTIONS]
        if all(lineups) and len({h for lu in lineups for h in lu}) != 12:
            # A hero on both sides: one of the readings is wrong, neither is given
            # (Codex extras r2 #12).
            for f in FACTIONS:
                ctx.pop(f"{f}_heroes", None)
        return ctx


def _trackable(e) -> bool:
    """Line geometry the feed tracker reads: a box, and a fingerprint carrying the panel
    widths at 6 and 7. The contract does not require a fingerprint (Codex week40 r1 #14).
    Readers may give numpy integers, hence `Integral`."""
    fp, box = e.fingerprint, e.box
    return (
        isinstance(box, tuple)
        and len(box) == 4
        and all(isinstance(v, Integral) for v in box)
        and isinstance(fp, tuple)
        and len(fp) >= 8
        and isinstance(fp[6], Integral)
        and (fp[7] is None or isinstance(fp[7], Integral))
    )


def other_f(faction: str) -> str:
    return "sapphire" if faction == "amber" else "amber"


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
