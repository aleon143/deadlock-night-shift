"""Match-state engine: observations in, confirmed events and a state snapshot out.

The engine is a deterministic function of the observation stream (plus corrections), so
replaying stored observations rebuilds exactly the same events. It keeps five things apart:

- screen position (`left` / `right`): where the HUD draws something;
- faction (`amber` / `sapphire`): read per game from the colour of the soul bars;
- team (organisation): from the name drawn next to that bar, cross-checked with the
  registry row for the on-screen match ID;
- the side that benefits from an event and the side affected by it;
- player and hero: a HUD slot, named only when the name was read.

A reading that fails a check is stored as an observation and left out of the state. Nothing
is filled in: an unknown stays `None`.
"""

from __future__ import annotations

import hashlib
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any, Protocol

from dlns_live.engine.clock import ClockDecision, ClockTracker
from dlns_live.engine.extras import ExtraTracker, valid_draft
from dlns_live.engine.filters import DebouncedFlag, ValueFilter, Voter
from dlns_live.vision.hud import SCREENS, HudObservation
from dlns_live.vision.parse import normalize_name

FACTIONS = ("amber", "sapphire")
DEAD_P = 0.5
GAP_BREAKS_KILLS_S = 12.0  # an unobserved stretch this long can hide a whole death
# Owner decision D38 (2026-12-20): nobody dies before this game time. Over all 548 DLNS
# matches (label_source = api) the earliest first death is at 36 s and none is at or before
# 30 s. A stretch the engine did not see that ends by then hid no death, so a game picked up
# by then keeps a complete kill count, and a portrait read dead by then is a misreading. It
# is an assumption, not an observation: each match that relies on it gets an `assumption`
# event, and `eval.no_early_death` checks it against the API once the match is archived.
NO_DEATH_BEFORE_S = 30
MATCH_ID_MIN_VOTES = 3
# D39: a match-ID read below this confidence or with fewer digits is ignored. On 9 scans,
# 2,836 of 2,842 reads have confidence 1.0; DLNS IDs have 8 or 9 digits.
ID_MIN_CONFIDENCE = 1.0
ID_MIN_DIGITS = 6
MATCH_ID_MIN_SHARE = 0.6
UNREGISTERED_MIN_VOTES = 5
UNREGISTERED_MIN_SHARE = 0.8
# Own reads a registered ID needs before unregistered misreads of it count for it (D48): one
# could itself be a misread of a game that is not in the registry.
REGISTERED_NEAR_MIN_READS = 2
BREAK_HOLD_MAX_S = 15.0  # after a break, how long to wait for a readable match ID
HUD_GAP_RESETS_ID_VOTES_S = 20.0  # after a break the next game may be a different match
SOULS_FRESH_S = 15  # a team total older than this is not a current observation
# A team total is believed only next to the six player boxes of its frame. Measured on three
# scanned games (8,313 frames with all boxes read): the total sits up to 2k below the sum of
# the boxes in a quarter of the frames (the reason is not established) and above their upper
# bound almost only when a box was misread. Outside this band the total is not used.
SOULS_BELOW_BOXES = 3000  # at most; 1k plus 5% of the box sum when that is less
SOULS_ABOVE_BOXES = 500
# The team total is drawn in whole thousands, rounded down, so the API total usually lies in
# [shown, shown + 1000), but not always (5 of 49 readings outside, up to 1,183 beyond). The
# model was trained on exact API totals; +500 is an empirical estimate measured at the API
# snapshots of four matches (49 readings, all at least 10k): median error 602 for the shown
# value, 227 with this offset; the player boxes did worse (D25).
SOULS_SHOWN_FLOOR_MID = 500
# The API's stats snapshots, which the model was trained on, come every 180 s up to 15 min and
# every 300 s after (DLNS and high-rank datasets alike), and `*_souls_180s` is the gain since
# the previous snapshot scaled to 180 s (contract section 2). The engine measures its gain over
# the same span: 180 s up to `SOULS_RATE_LONG_AFTER_S`, 300 s after (docs/reports/souls.md).
SOULS_RATE_LONG_AFTER_S = 900
SOULS_RATE_SPANS = (180, 300)
DRAFT_MAX_AGE_S = 1200  # a draft shown longer ago than this before a game is not its draft
PORTRAIT_RECONFIRM_READS = (
    3  # agreeing readings of a portrait after a break before its state counts
)
# A portrait the classifier holds dead on at least STUCK_DEAD_SHARE of its readings (after
# STUCK_MIN_READS of them), while a ticking countdown backs fewer than STUCK_COUNTDOWN_SHARE
# of those dead readings, is misread: week 52, 100502891, a pale hero rated dead on 97.9 % of
# frames with a countdown on 10.7 %, which hid all 8 of its deaths. From then on, for the
# rest of the match, that portrait is dead only while its countdown ticks. In Codex's replay
# of the engine's own tally (week-52 r1 #11, r2 H) the next highest portrait is at 17.0 % on
# week 52 (100521177, right 3) and 24.7 % on the other games (109111762, right 4).
STUCK_MIN_READS = 60
STUCK_DEAD_SHARE = 0.5
STUCK_COUNTDOWN_SHARE = 0.25
KILL_WINDOW_S = 180
# Kill-feed witness (D33): with the feed being read, a portrait death counts as a kill only
# once a kill line of the same victim side pairs with it, one line per death, within
# WITNESS_WINDOW_S of the portrait time; unpaired after WITNESS_WAIT_S it is recorded as
# uncertain and not counted. Windows chosen on the four scanned games; week 40 is the test.
WITNESS_WINDOW_S = (-12, 10)  # a portrait may confirm ~10 s late under an overlay
# One second past the window, so a line first seen at +10 s gets the second frame it needs
# (Codex week-40 r1 #10).
WITNESS_WAIT_S = 11
WITNESS_LATE_S = 0
# A Rejuvenator revive's countdown is read at once, so its own kill line is shown within a few
# seconds of it; a wider window lets it take the next death's line (85214988 at 1259 s took
# the line of the death at 1265 s).
REVIVE_WITNESS_WINDOW_S = (-3, 3)
# For its first NEAR_WAIT_S a death takes only a line from NEAR_S before it on: an earlier
# line may be another death's, and its own may not be confirmed yet (100521177 at 958 s took
# the line of 947 s one second before its own was confirmed).
NEAR_S = 3
NEAR_WAIT_S = 3
# Assignment costs: leaving an ordinary death without a line costs more than any time gap
# or any revive, so as many ordinary deaths as possible are witnessed first.
MISREAD_RELEASE_READS = 3  # alive readings in a row that end a misread hold
# A portrait under a status badge (a yellow bar across it) reads alive while dead: the bar
# breaks the classifier and covers the countdown (five runs in ten games,
# docs/reports/alive-accuracy.md). A portrait held dead keeps that state under the badge
# for up to this long, unless its countdown in evidence has run out.
BADGE_HOLD_MAX_S = 30
UNMATCHED_DEATH_COST = 1000.0
UNMATCHED_REVIVE_COST = 100.0
# Decisions wait for evidence about to arrive (Codex week-52 r3 #2). A portrait death is
# confirmed on its second reading, so it joins the assignment up to this long after its
# onset; a line read as a kill once is confirmed (or not) on its next frames, and while one
# is on screen the deaths it could serve wait up to PENDING_LINE_GRACE_S past their deadline.
PORTRAIT_CONFIRM_LAG_S = 2
PENDING_LINE_GRACE_S = 2
# The feed counts as a witness only while it is working: at least one of the last
# WITNESS_HISTORY resolved deaths had a kill line and at least WITNESS_MIN_SHARE of them did.
# Otherwise (another broadcast's feed style, week 40) unconfirmed deaths are counted as before.
WITNESS_HISTORY = 10
WITNESS_MIN_SHARE = 0.5


def _misread_of(read: int, current: int) -> bool:
    """Whether `read` is probably `current` read badly. On three scanned games 15% of the
    reads of the on-screen match ID were wrong (74 of 496): mostly digits dropped
    (112691800 as 12691800, 109111762 as 911762), sometimes a digit swapped for another
    (112714806 as 112714906), sometimes both (112714806 as 2714805). IDs of different games
    in a series differ in far more places. So a read is taken as the current ID when it is
    within two edits of it, or when it is the current ID with up to three digits dropped and
    at most one other digit wrong."""
    a, b = str(read), str(current)

    def distance(drop_cost: int) -> int:
        row = [j * drop_cost for j in range(len(b) + 1)]
        for i, ca in enumerate(a, 1):
            prev, row[0] = row[0], i
            for j, cb in enumerate(b, 1):
                prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + drop_cost, prev + (ca != cb))
        return row[-1]

    if distance(1) <= 2:
        return True
    return len(a) >= 6 and 0 < len(b) - len(a) <= 3 and distance(0) <= 1


def _counted_kill(e: Event) -> bool:
    """A death event that counts as a kill and has a game time."""
    return (
        e.type == "death"
        and e.status != "voided"
        and e.game_time_s is not None
        and e.evidence.get("counted_as_kill", not e.evidence.get("rejuvenator_revive"))
    )


def _box_step(v: float) -> int:
    """Display step of a player soul box: exact under 1000, "4.8k" to 10k, "12k" above."""
    return 0 if v < 1000 else 100 if v < 10000 else 1000


def other(faction: str) -> str:
    return "sapphire" if faction == "amber" else "amber"


class Registry(Protocol):
    def registry_game(self, match_id: int) -> Any: ...
    def team_for_name(self, name: str) -> str | None: ...
    def team_name(self, team_id: str | None) -> str | None: ...


@dataclass
class Event:
    event_id: str
    match_key: str
    type: str
    status: str  # confirmed | uncertain | voided
    game_time_s: int | None
    video_time_s: float
    side: str | None  # faction that benefited
    affected_side: str | None
    subject: str | None
    confidence: float
    evidence: dict
    team_id: str | None = None
    affected_team_id: str | None = None
    player: str | None = None
    hero_id: int | None = None


@dataclass
class MatchState:
    match_key: str
    source_id: str
    first_video_time_s: float
    match_id: int | None = None
    registry_known: bool | None = None
    series_id: str | None = None
    game_number: int | None = None
    amber_screen: str | None = None
    names: dict[str, str | None] = field(default_factory=lambda: {"amber": None, "sapphire": None})
    team_ids: dict[str, str | None] = field(
        default_factory=lambda: {"amber": None, "sapphire": None}
    )
    side_status: str = "unverified"
    side_evidence: dict = field(default_factory=dict)
    last_video_time_s: float = 0.0
    kills: dict[str, int] = field(default_factory=lambda: {"amber": 0, "sapphire": 0})
    kills_complete: bool = True
    # The kill count is complete only because of `NO_DEATH_BEFORE_S` (D38): set on first use.
    assumes_no_early_death: bool = False
    unobserved_s: float = 0.0
    events: list[Event] = field(default_factory=list)
    structures_lost: dict[str, dict[str, int]] = field(
        default_factory=lambda: {f: {} for f in FACTIONS}
    )
    objectives_observed: bool = False
    end_read: bool = False  # the scoreboard was read (its event may have been voided)
    # The match ID the accepted scoreboard named: the result's identity, and the only ID a
    # provisional match may take once its result is in (Codex late r6 #1, #3).
    scoreboard_match_id: int | None = None
    winner: str | None = None  # faction, once the post-game scoreboard was read
    final_game_time_s: int | None = None


@dataclass
class Tick:
    video_time_s: float
    phase: str  # in_game | paused | replay | unknown
    clock: ClockDecision
    match: MatchState | None
    new_events: list[Event]
    state: dict
    features: dict | None
    new_match: bool = False


class Engine:
    def __init__(
        self,
        source_id: str,
        registry: Registry | None = None,
        corrections: list[dict] | None = None,
    ) -> None:
        self.source_id = source_id
        self.registry = registry
        self.corrections = corrections or []
        self.voided = {
            c["payload"]["event_id"] for c in self.corrections if c["kind"] == "void_event"
        }
        self.clock = ClockTracker()
        self.match: MatchState | None = None
        self.finished_ids: set[int] = set()
        self._unidentified = 0
        self._id_votes = Voter(12)
        # Why frames are being kept away from the current game, if they are: "replay" (the
        # screen showed the ID of a finished game) or "pending" (it showed another ID that
        # is not confirmed yet). Sticky: a frame without a readable ID does not lift it.
        self._hold: str | None = None
        self._hold_ok = 0
        self._last_read: int | None = None
        self._last_read_v: float | None = None
        self._frame_read: tuple[float, int] | None = None  # this frame's valid ID read
        # IDs read on frames of the clock's candidate track, keyed by the track's first video
        # time: the only evidence that a restarted clock is a rerun of the same game. Kept
        # across a HUD gap while the track continues; reads on another track never count
        # (Codex late r8 #1).
        self._cand_ids: tuple[float, set[int]] | None = None
        # Unregistered misreads that helped to name a registered game -> its ID (D48a), and
        # which IDs read so far are one digit from a registered game.
        self._aliases: dict[int, int] = {}
        self._neighbour: dict[int, bool] = {}
        # Scoreboard IDs whose result was read, voided or not: never read again (Codex late
        # r8 #3).
        self.ended_scoreboards: set[int] = set()
        self._hold_since_v = 0.0
        self._hold_by_break = False
        self._last_hud_v: float | None = None
        self._postgame_votes = Voter(4)
        self._faction_votes = {s: Voter(30) for s in SCREENS}
        self._name_votes = {s: Voter(30) for s in SCREENS}
        # Events settled outside a frame's own updates (a match change, a coverage break),
        # handed out with the next tick so they are stored.
        self._carry: list[Event] = []
        self._last_obs: HudObservation | None = None  # for the end-of-recording tick
        self._frame_n = 0  # frames processed, of any kind
        self._features_ok = False  # the last in-game tick offered features to the model
        self._reset_trackers()

    # --- per-match trackers ---------------------------------------------------------------

    def _reset_screen_trackers(self) -> None:
        """Everything keyed by screen side or faction of the current mapping."""
        self.souls = {
            f: ValueFilter(max_drop=2000, max_jump=5000, rate_per_s=500) for f in FACTIONS
        }
        self.player_souls = {
            s: [
                ValueFilter(max_drop=1500, max_jump=3000, rate_per_s=120, agree_tol=300)
                for _ in range(6)
            ]
            for s in SCREENS
        }
        # Two frames to believe a death, three to believe a respawn: a flash over a grey
        # portrait must not end a death and start a second one.
        self.dead = {s: [DebouncedFlag(2, 3) for _ in range(6)] for s in SCREENS}
        self._souls_hist: dict[str, dict[int, float]] = {f: {} for f in FACTIONS}
        self._souls_est: dict[str, float | None] = {f: None for f in FACTIONS}
        self._souls_checked = {f: False for f in FACTIONS}
        # Per portrait: when it was last read, and the first reading after a break.
        self._slot_seen_v: dict[str, list[float | None]] = {s: [None] * 6 for s in SCREENS}
        self._slot_resume_v: dict[str, list[float | None]] = {s: [None] * 6 for s in SCREENS}
        # Readings of each portrait since its last break (Codex extras r1 #11).
        self._slot_reads: dict[str, list[int]] = {s: [0] * 6 for s in SCREENS}
        # Per portrait: readings, readings rated dead, of those backed by a countdown, and
        # whether the classifier is set aside for it (`STUCK_*`).
        self._slot_tally: dict[str, list[list[int]]] = {
            s: [[0, 0, 0] for _ in range(6)] for s in SCREENS
        }
        self._classifier_off: dict[str, list[bool]] = {s: [False] * 6 for s in SCREENS}
        self._slot_tally_t: dict[str, list[int | None]] = {s: [None] * 6 for s in SCREENS}
        self._misread_hold: dict[str, list[bool]] = {s: [False] * 6 for s in SCREENS}
        # Game time a badged portrait began to be held dead (`BADGE_HOLD_MAX_S`).
        self._badge_since: dict[str, list[int | None]] = {s: [None] * 6 for s in SCREENS}
        self._hold_alive_run: dict[str, list[int]] = {s: [0] * 6 for s in SCREENS}
        # The frame number of each slot's last reading: alive readings count as "in a row"
        # only on consecutive frames (Codex week-52 r4 D).
        self._hold_last_n: dict[str, list[int | None]] = {s: [None] * 6 for s in SCREENS}

    def _reset_trackers(self) -> None:
        self._reset_screen_trackers()
        self.extras = ExtraTracker()
        self._awaiting_witness: list[dict] = []  # portrait deaths waiting for a kill line
        # Decided at a coverage break but dated after its clock: (death, witness, unwitnessed).
        self._deferred: list[tuple] = []
        self._witness_hist: deque[bool] = deque(maxlen=WITNESS_HISTORY)
        # A draft shown before this game, used once (Codex extras r1 #3).
        pending = getattr(self, "_last_draft", None)
        self._last_draft = None
        if (
            pending is not None
            and self._now_v is not None
            and self._now_v - pending[0] <= DRAFT_MAX_AGE_S
        ):
            self.extras.draft = pending[1]
        self._last_live: tuple[int, float] | None = None  # (game time, video time)
        self._full_cover_v: float | None = None  # last frame with clock and all portraits
        self._now_v: float | None = None
        self._reconfirm = 0  # consistent frames still needed after a contradicting one
        self._window_gap_t: int | None = None  # game time when kill coverage last resumed
        self._conf = {"clock": 0.0, "souls": 0.0, "match_id": 0.0}

    def _start_match(
        self, video_time_s: float, match_id: int | None, *, keep_clock: bool = False
    ) -> None:
        if self.match is not None and self.match.match_id is not None:
            self.finished_ids.add(self.match.match_id)
        elif self.match is not None and self.match.winner is not None:
            # An unnamed game whose result is in is finished under its scoreboard's ID (Codex
            # late r7 #2): that ID never names a later segment, nor gives it that result.
            assert self.match.scoreboard_match_id is not None
            self.finished_ids.add(self.match.scoreboard_match_id)
        if self.match is not None:
            # Deaths still waiting for a kill line belong to the outgoing match (Codex
            # week-40 r1 #9).
            self._carry += self._settle_pending()
        self._reset_trackers()
        if not keep_clock:
            self.clock.reset()
        self._postgame_votes.reset()
        for v in (*self._faction_votes.values(), *self._name_votes.values()):
            v.reset()
        if match_id is None:
            self._unidentified += 1
            key = f"{self.source_id}#u{self._unidentified}"
        else:
            key = f"{self.source_id}#{match_id}"
        self.match = MatchState(
            key,
            self.source_id,
            video_time_s,
            match_id=match_id,
        )

    # --- identification -------------------------------------------------------------------

    @property
    def held(self) -> str | None:
        """ "replay" while the screen shows a finished game (a highlight or a rerun),
        "pending" while it shows an ID that may be another game; None when frames may update
        the current game."""
        return self._hold

    @property
    def identity_settled(self) -> bool:
        """The current game's match ID is confirmed and is what the screen showed last.
        While this is False the pipeline reads the match ID on every frame."""
        lead = self._id_votes.leader()
        return (
            self.match is not None
            and self.match.match_id is not None
            and self._hold is None
            and lead is not None
            and lead[0] == self.match.match_id
            and lead[1] >= MATCH_ID_MIN_VOTES
            and self._last_read in (None, self.match.match_id)
        )

    def wants_identity(self, video_time_s: float) -> bool:
        """Whether the match ID should be read on the frame at `video_time_s`: always until
        the identity is settled, and on the first frame after a break, which may open
        another game."""
        gap = self._last_hud_v is None or (
            video_time_s - self._last_hud_v > HUD_GAP_RESETS_ID_VOTES_S
        )
        return gap or not self.identity_settled

    def _corrected_match_id(self, video_time_s: float) -> int | None:
        for c in self.corrections:
            p = c["payload"]
            if c["kind"] == "set_match_id" and p["from_s"] <= video_time_s <= p["to_s"]:
                return int(p["match_id"])
        return None

    def _confirmed_match_id(self, video_time_s: float) -> tuple[int, bool, float] | None:
        forced = self._corrected_match_id(video_time_s)
        if forced is not None:
            return forced, True, 1.0
        lead = self._id_votes.leader()
        if lead is None:
            return None
        value, n, share = lead
        known = self.registry is None or self.registry.registry_game(int(value)) is not None
        if known and n >= MATCH_ID_MIN_VOTES and share >= MATCH_ID_MIN_SHARE:
            return int(value), self.registry is not None, share
        pooled = self._pooled_registered()
        if pooled is not None:
            return pooled[0], True, pooled[1]
        if not known and n >= UNREGISTERED_MIN_VOTES and share >= UNREGISTERED_MIN_SHARE:
            votes = self._id_votes.votes
            if self._registered_neighbour(int(value)) and len(votes) < (votes.maxlen or 0):
                # One digit from a registered game: probably that game misread, so it needs
                # a full window (at 720p 112691800 read as 112691900 on 59 frames).
                return None
            return int(value), False, share
        return None

    def _registered_neighbour(self, read: int) -> bool:
        """Whether a registered game's ID differs from `read` in exactly one digit."""
        if self.registry is None:
            return False
        if read not in self._neighbour:
            text = str(read)
            self._neighbour[read] = any(
                self.registry.registry_game(int(text[:i] + d + text[i + 1 :])) is not None
                for i in range(len(text))
                for d in "0123456789"
                if d != text[i]
            )
        return self._neighbour[read]

    def _pooled_registered(self) -> tuple[int, float] | None:
        """The registered game the current votes agree on (ID, share) once unregistered
        misreads of it count as its votes. It must have been read itself at least
        `REGISTERED_NEAR_MIN_READS` times, a misread that fits two registered games in the
        window counts for neither, and the teams on screen must not contradict it."""
        if self.registry is None:
            return None
        counts = Counter(int(x) for x in self._id_votes.votes)
        registered = [x for x in counts if self.registry.registry_game(x) is not None]
        pools = {r: [r] for r in registered}
        for x in counts:
            if x not in pools:
                fits = [r for r in registered if _misread_of(x, r)]
                if len(fits) == 1:
                    pools[fits[0]].append(x)
        total = sum(counts.values())
        current = self.match.match_id if self.match is not None else None
        for r, reads in pools.items():  # a share above one half: at most one can pass
            if current is not None and current != r and _misread_of(current, r):
                continue  # already followed under that ID: never renamed or started twice
            support = sum(counts[x] for x in reads)
            if (
                counts[r] >= REGISTERED_NEAR_MIN_READS
                and support >= MATCH_ID_MIN_VOTES
                and support / total >= MATCH_ID_MIN_SHARE
                and not self._teams_contradict(r)
            ):
                self._aliases = {x: r for x in reads if x != r}
                return r, support / total
        return None

    def _teams_contradict(self, match_id: int) -> bool:
        """Whether the teams read on screen for the still unnamed game are not the ones the
        registry has for `match_id`, side by side."""
        m = self.match
        reg = self.registry.registry_game(match_id) if self.registry is not None else None
        if m is None or m.match_id is not None or reg is None:
            return False
        shown = m.side_evidence.get("top_bar_team_ids") or {}
        return any(shown.get(f) and shown[f] != reg[f"{f}_team"] for f in FACTIONS)

    def _read_identity(self, obs: HudObservation) -> None:
        v = obs.video_time_s
        self._frame_read = None
        current = self.match.match_id if self.match is not None else None
        if self._last_hud_v is not None and v - self._last_hud_v > HUD_GAP_RESETS_ID_VOTES_S:
            self._id_votes.reset()  # votes from before the break say nothing about this game
            self._last_read, self._hold_ok = None, 0
            # What follows a break may be another game. A replay hold stays; otherwise
            # frames wait until the ID on screen says which game this is.
            if self._hold is None and current is not None:
                self._hold, self._hold_since_v, self._hold_by_break = "pending", v, True
        self._last_hud_v = v
        read = obs.match_id.value if obs.match_id is not None else None
        if read is not None and (
            obs.match_id.confidence < ID_MIN_CONFIDENCE or len(str(read)) < ID_MIN_DIGITS
        ):
            # A weak or truncated read ("MATCHL 0092117" -> 92117 at 0.5 on week 52) is no
            # evidence: it neither votes nor holds frames (D39).
            read = None
        if read is None:
            if (
                self._hold == "pending"
                and self._hold_by_break
                and v - self._hold_since_v > BREAK_HOLD_MAX_S
            ):
                # No ID could be read at all for this long after the break: go on with the
                # game that was running rather than stay blind (the clock still guards it).
                self._hold = None
            return
        # A finished game's ID, or a misread of one: a highlight or rerun. One read is
        # enough to stop; a wrong stop costs a frame or two, a highlight taken for live
        # play costs invented events. Not a vote for the current game.
        if (
            current is not None
            and read not in self.finished_ids
            and (read == current or _misread_of(read, current))
            and any(_misread_of(read, f) for f in self.finished_ids)
        ):
            # A misread that fits the current game and a finished one (week 52: 10052029
            # for 100512229 and for 100502891) says nothing either way (D39).
            return
        if any(read == f or _misread_of(read, f) for f in self.finished_ids):
            self._hold, self._hold_ok, self._hold_by_break = "replay", 0, False
            return
        if current is not None and self._aliases.get(read) == current:
            read = current  # a misread that helped to name this game is a read of it
        if current is not None and read != current and _misread_of(read, current):
            return  # the current ID read badly: no vote, no evidence either way
        self._last_read, self._last_read_v = read, v
        self._frame_read = (v, read)
        self._id_votes.add(read)
        if current is None:
            return
        if read == current:
            if self._hold is not None:
                self._hold_ok += 1
                if self._hold_ok >= (2 if self._hold == "replay" else 1):
                    self._hold, self._hold_ok = None, 0
        else:
            # Another ID entirely. Frames are held from this one on, through unreadable
            # frames too, until this ID is confirmed or the current one is read again.
            self._hold_ok = 0
            if self._hold is None:
                self._hold, self._hold_since_v = "pending", v
            self._hold_by_break = False

    def _identify(self, obs: HudObservation) -> bool:
        """Update match identity from this frame. Returns True if a new match started. The
        ID of a game already finished in this source is never given to another segment."""
        confirmed = self._confirmed_match_id(obs.video_time_s)
        if confirmed is not None and confirmed[0] in self.finished_ids:
            confirmed = None
        started = False
        if confirmed is not None:
            match_id, known, share = confirmed
            self._conf["match_id"] = share
            if self.match is None:
                self._start_match(obs.video_time_s, match_id)
                started = True
            elif (
                self.match.match_id is None
                and self.match.winner is not None
                and self.match.scoreboard_match_id != match_id
            ):
                # The unnamed game's result was read for another ID: this is a new game, and
                # the result is never renamed onto it (Codex late r6 #1).
                self._start_match(obs.video_time_s, match_id)
                started = True
            elif self.match.match_id is None:
                # Attach the ID to the game already being tracked: same game, now named.
                self.match.match_id = match_id
                self.match.match_key = f"{self.source_id}#{match_id}"
                for e in self.match.events:
                    e.match_key = self.match.match_key
                self._hold, self._hold_ok = None, 0
            elif self.match.match_id != match_id:
                # The frames since this ID first appeared were held back, so they belong
                # to neither game; the new one starts here.
                self._start_match(obs.video_time_s, match_id)
                started = True
            if self.match.match_id == match_id:
                self.match.registry_known = known
        elif self.match is None:
            self._start_match(obs.video_time_s, None)
            started = True
        if started:
            self._hold, self._hold_ok = None, 0
        return started

    def _screen_of(self, faction: str) -> str | None:
        m = self.match
        if m is None or m.amber_screen is None:
            return None
        if faction == "amber":
            return m.amber_screen
        return "right" if m.amber_screen == "left" else "left"

    def _update_sides(self, obs: HudObservation) -> bool:
        """Vote on factions and names. Returns False when this frame may not be used for
        anything that depends on which side is which: its bar colours contradict the
        mapping, or a contradiction was seen and two consistent frames have not followed."""
        m = self.match
        assert m is not None
        shown = {s: obs.bar_faction.get(s) for s in SCREENS}
        for s in SCREENS:
            self._faction_votes[s].add(shown[s])
        expected_left = None
        if m.amber_screen is not None:
            expected_left = "amber" if m.amber_screen == "left" else "sapphire"
        agrees = shown["left"] in FACTIONS and shown["right"] == other(shown["left"])
        if agrees and expected_left is not None and shown["left"] != expected_left:
            agrees = False
        if agrees and expected_left is not None:
            # Names are evidence for a screen side only on a frame whose colours fit a
            # mapping that already exists: a name read before that cannot be tied to one.
            for s in SCREENS:
                t = obs.team_name.get(s)
                if t is not None and t.confidence >= 0.5 and len(normalize_name(t.text)) >= 2:
                    self._name_votes[s].add(t.text.strip())
        lead = self._faction_votes["left"].leader()
        if lead is None:
            return False
        left_faction, n, share = lead
        if n < 3:
            return False
        evidence: dict[str, Any] = {
            "bar_colour": {"left": left_faction, "votes": n, "share": round(share, 3)}
        }
        conflict = share < 0.9
        amber_screen = "left" if left_faction == "amber" else "right"
        if m.amber_screen is not None and m.amber_screen != amber_screen:
            # The majority flipped: what was tracked per screen side belongs to the other
            # faction now, and deaths may have been credited to the wrong side.
            self._reset_screen_trackers()
            self.extras.reset_screens()  # hero, respawn and glow readings were per screen
            m.kills_complete = False
            self._window_gap_t = None  # set again when the portraits are next read
            self._reconfirm = 2
            for v in self._name_votes.values():
                v.reset()
        m.amber_screen = amber_screen
        screen_teams: dict[str, str | None] = {}
        for f in FACTIONS:
            name_lead = self._name_votes[self._screen_of(f)].leader()
            m.names[f] = str(name_lead[0]) if name_lead else None
            screen_teams[f] = (
                self.registry.team_for_name(m.names[f]) if self.registry and m.names[f] else None
            )
        evidence["top_bar_names"] = dict(m.names)
        evidence["top_bar_team_ids"] = dict(screen_teams)

        forced = next(
            (
                c["payload"]
                for c in self.corrections
                if c["kind"] == "set_sides" and c["payload"].get("match_id") == m.match_id
            ),
            None,
        )
        reg = (
            self.registry.registry_game(m.match_id)
            if self.registry and m.match_id is not None
            else None
        )
        reg_teams = {"amber": reg["amber_team"], "sapphire": reg["sapphire_team"]} if reg else None
        if reg is not None:
            m.series_id, m.game_number = reg["series_id"], reg["game_number"]
            evidence["registry"] = reg_teams
        if forced is not None:
            m.team_ids = {"amber": forced["amber_team"], "sapphire": forced["sapphire_team"]}
            m.side_status = "confirmed"
            evidence["correction"] = forced
        else:
            # The name drawn next to a bar is direct evidence for this broadcast; the
            # registry row is the cross-check.
            m.team_ids = {
                f: screen_teams[f] or (reg_teams[f] if reg_teams else None) for f in FACTIONS
            }
            seen = [f for f in FACTIONS if screen_teams[f]]
            if reg_teams and seen:
                agree = all(screen_teams[f] == reg_teams[f] for f in seen)
                conflict = conflict or not agree
                m.side_status = "confirmed" if agree and not conflict else "conflict"
            else:
                m.side_status = "conflict" if conflict else "unverified"
        if self.registry is not None:
            for f in FACTIONS:
                if m.names[f] is None and m.team_ids[f]:
                    m.names[f] = self.registry.team_name(m.team_ids[f])
        m.side_evidence = evidence
        if shown["left"] != left_faction or shown["right"] != other(left_faction):
            self._reconfirm = 2
            return False
        if self._reconfirm > 0:
            self._reconfirm -= 1
        return self._reconfirm == 0

    # --- events ---------------------------------------------------------------------------

    def _event_id(self, type_: str, subject: str, video_time_s: float) -> str:
        """The source, what happened, to what, and the video time it was first seen at.
        None of these moves when a match ID is confirmed late or a correction shifts where a
        game starts, so a correction that names an event keeps applying."""
        raw = f"{self.source_id}|{type_}|{subject}|{round(video_time_s * 1000)}"
        return hashlib.sha1(raw.encode()).hexdigest()[:16]

    def _emit(
        self,
        type_: str,
        subject: str,
        video_time_s: float,
        game_time_s: int | None,
        side: str | None,
        affected: str | None,
        confidence: float,
        evidence: dict,
        status: str = "confirmed",
    ) -> Event:
        m = self.match
        assert m is not None
        event_id = self._event_id(type_, subject, video_time_s)
        if type_ == "match_end":
            event_id = self._end_event_id(video_time_s)
        if event_id in self.voided or (type_ == "match_end" and self._end_voided(video_time_s)):
            status = "voided"
        e = Event(
            event_id,
            m.match_key,
            type_,
            status,
            game_time_s,
            video_time_s,
            side,
            affected,
            subject,
            confidence,
            evidence,
            team_id=m.team_ids.get(side) if side else None,
            affected_team_id=m.team_ids.get(affected) if affected else None,
        )
        m.events.append(e)
        return e

    def _end_event_id(self, video_time_s: float) -> str:
        """The result's event ID: one per match, whichever scoreboard frame it was read on.
        Keyed on the match ID, or for a match not yet named on the ID its scoreboard reads, so
        it stays the same when the ID is learnt later or set by a correction, and a void of
        it still applies (Codex late r6 #3)."""
        m = self.match
        assert m is not None
        mid = m.match_id if m.match_id is not None else m.scoreboard_match_id
        if mid is None:
            return self._event_id("match_end", "match", video_time_s)
        raw = f"{self.source_id}|match_end|{mid}"
        return hashlib.sha1(raw.encode()).hexdigest()[:16]

    def _end_voided(self, video_time_s: float) -> bool:
        """The result read at `video_time_s` was voided: under its ID, or under the ID a
        result of an unnamed match had before D45f (its video time), so a void stored then
        still applies (Codex late r7 #3)."""
        legacy = self._event_id("match_end", "match", video_time_s)
        canonical = self._end_event_id(video_time_s)
        if legacy in self.voided:
            # The void stays with the result for the rest of the run, whatever video time
            # its scoreboard is shown at again (Codex late r8 #3).
            self.voided.add(canonical)
        return canonical in self.voided

    def _coverage_break(self, m: MatchState, game_time_s: int) -> None:
        """Something may have gone unseen: the kill count is short by an unknown number, and
        a portrait found dead at its next reading died at an unknown time. Deaths waiting
        for a kill line are settled on what was seen before it (Codex week-40 r1 #9)."""
        self._carry += self._settle_pending(game_time_s)
        if not self._rely_on_floor(m, game_time_s, "coverage_gap"):
            m.kills_complete = False
            self._window_gap_t = game_time_s
        self.extras.coverage_break()
        for s in SCREENS:
            for i in range(6):
                self.dead[s][i].break_run()
                self._slot_resume_v[s][i] = None
                self._slot_seen_v[s][i] = None  # its state is unknown until read again
                self._slot_reads[s][i] = 0
                self._hold_alive_run[s][i] = 0  # alive readings either side do not join

    def _rely_on_floor(
        self, m: MatchState, game_time_s: int, reason: str, video_time_s: float | None = None
    ) -> bool:
        """True if nothing unseen up to `game_time_s` can be a death (D38). The first time a
        match relies on it, an `assumption` event records it (label_source weak)."""
        if not m.kills_complete or game_time_s > NO_DEATH_BEFORE_S:
            return False
        if not m.assumes_no_early_death:
            m.assumes_no_early_death = True
            v = video_time_s if video_time_s is not None else m.last_video_time_s
            self._carry.append(
                self._emit(
                    "assumption",
                    "no_death_before",
                    v,
                    game_time_s,
                    None,
                    None,
                    1.0,
                    {
                        "no_death_before_s": NO_DEATH_BEFORE_S,
                        "reason": reason,
                        "label_source": "weak",
                    },
                )
            )
        return True

    def _update_deaths(self, obs: HudObservation, game_time_s: int) -> list[Event]:
        """Runs on every trusted frame, with or without portrait readings: a portrait that
        goes unread for `GAP_BREAKS_KILLS_S` breaks coverage by itself."""
        m = self.match
        assert m is not None and m.amber_screen is not None
        out: list[Event] = []
        v, t = obs.video_time_s, game_time_s
        probs_by_screen = obs.player_dead_p or {}
        full = True
        for s in SCREENS:
            faction = "amber" if s == m.amber_screen else "sapphire"
            row = probs_by_screen.get(s) or []
            for i in range(6):
                p = row[i] if i < len(row) else None
                seen = self._slot_seen_v[s][i]
                never = seen is None and (t > GAP_BREAKS_KILLS_S or not m.kills_complete)
                lapsed = seen is not None and v - seen >= GAP_BREAKS_KILLS_S
                if never or lapsed:
                    # Unread for too long (or the game was joined late): a death here may
                    # have been missed. While it lasts the 180 s window keeps restarting.
                    # Before `NO_DEATH_BEFORE_S` nobody can have died, so the count stays
                    # complete (D38), but readings either side of the gap still do not
                    # combine (Codex week-52 r1 #3).
                    if not self._rely_on_floor(m, t, "unread_portrait", v):
                        m.kills_complete = False
                        self._window_gap_t = t
                    self.dead[s][i].break_run()
                    self._slot_resume_v[s][i] = None
                    self._slot_reads[s][i] = 0
                    self._hold_alive_run[s][i] = 0
                if p is None:
                    # Unread: alive readings either side of it are not "in a row" (Codex
                    # week-52 r3 #3).
                    full = False
                    self._hold_alive_run[s][i] = 0
                    continue
                self._slot_seen_v[s][i] = v
                if self._slot_resume_v[s][i] is None:
                    self._slot_resume_v[s][i] = v
                # A countdown ticking with the clock also shows a dead player (week 40, where
                # the portrait classifier is unsure on some heroes).
                ticking = self.extras.countdown_dead(s, i, t)
                # Read alive on `MISREAD_RELEASE_READS` frames in a row: the classifier works
                # here (one stray reading is not enough, Codex week-52 r2 D).
                # Any frame in between (no HUD, a replay, no clock, sides in doubt) breaks
                # the run (Codex week-52 r4 D).
                contiguous = self._hold_last_n[s][i] == self._frame_n - 1
                self._hold_last_n[s][i] = self._frame_n
                prev = self._hold_alive_run[s][i] if contiguous else 0
                run = prev + 1 if p < DEAD_P else 0
                self._hold_alive_run[s][i] = run
                if run >= MISREAD_RELEASE_READS:
                    self._misread_hold[s][i] = False
                stuck = self._classifier_stuck(s, i, t, p >= DEAD_P, ticking)
                countdown_only = stuck or self._misread_hold[s][i]
                dead_now = ticking if countdown_only else (p >= DEAD_P or ticking)
                dead_now = self._badge_hold(obs, s, i, t, dead_now)
                change = self.dead[s][i].update(dead_now, (v, t))
                if change is not None and change[0] and self.extras.continues_death(s, i, t):
                    continue  # the countdown of a death already counted, read again
                if self.dead[s][i].state:
                    self.extras.note_dead(s, i, t, new=change is not None)
                if self.dead[s][i].confirmed_now(PORTRAIT_RECONFIRM_READS):
                    # Seen again in its state on enough agreeing readings since the last
                    # break (Codex extras r2 #17): alive and dead time may use it.
                    self._slot_reads[s][i] = PORTRAIT_RECONFIRM_READS
                if change is None or not change[0]:
                    continue
                if change[2]:
                    # Dead on the first frames ever seen of this slot: that death was never
                    # observed, so the count is short by at least one. Before
                    # `NO_DEATH_BEFORE_S` it is a misreading instead (D38).
                    # Judged on the first dead reading, not the confirming one (r2 C).
                    if change[1][1] <= NO_DEATH_BEFORE_S:
                        self._rely_on_floor(m, change[1][1], "dead_at_first_sight", v)
                        self._misread(s, i)
                    else:
                        m.kills_complete = False
                        self._window_gap_t = t
                    continue
                first_v, first_t = change[1]
                if first_t <= NO_DEATH_BEFORE_S:
                    # A death this early is impossible under D38: a misreading, not a kill,
                    # whatever the state of coverage (Codex week-52 r1 #3, r2 C). The
                    # assumption is recorded when the count still relies on it.
                    self._rely_on_floor(m, first_t, "early_death", v)
                    self._misread(s, i)
                    continue
                # Dead at this portrait's first reading after a break: it died unseen.
                unseen = first_v <= self._slot_resume_v[s][i]
                # A death undone at once by a Rejuvenator credit: recorded, not counted as
                # a kill (the API, and so the model's training data, does not list them).
                revive = self.extras.is_revive(s, i, t)
                death = {
                    "screen": s,
                    "slot": i,
                    "faction": faction,
                    "first_v": first_v,
                    "first_t": first_t,
                    "v": v,
                    "p": float(p),
                    "unseen": unseen,
                    "revive": revive,
                    "classifier_off": self._classifier_off[s][i],
                }
                # A death voided by the operator is recorded at once: it takes no kill line
                # and says nothing about the feed (Codex week-40 r1 #12).
                voided = self._event_id("death", f"slot:{s}:{i}", first_v) in self.voided
                # A revive waits for a kill line too: one pairing with it makes it a death
                # the API lists (week 52, 100521177 at 947 s: 2 s countdown, credit held,
                # kill line shown).
                if not voided and self.extras.feed_watching(t):
                    self._awaiting_witness.append(death)  # counted once a kill line pairs
                    continue
                if t < first_t:
                    # The clock stepped back after its first reading: published once the
                    # clock reaches it again, like every other death (Codex week-52 r3 #6).
                    self._deferred.append((death, None, False))
                    continue
                out.append(self._emit_death(death, witness=None))
        out += self._resolve_witnesses(t)
        if full:
            last = self._full_cover_v
            if last is None:
                m.unobserved_s += t if t > GAP_BREAKS_KILLS_S else 0
            elif v - last >= GAP_BREAKS_KILLS_S:
                m.unobserved_s += v - last
            self._full_cover_v = v
        return out

    def _badge_hold(self, obs: HudObservation, s: str, i: int, t: int, dead_now: bool) -> bool:
        """`dead_now`, except that a portrait held dead stays dead while a status badge covers
        it, for at most `BADGE_HOLD_MAX_S` and not past the end of its countdown in evidence.
        A badged portrait can still turn dead: only the flip to alive is held. The limit runs
        from the first held frame of the death episode and survives single dead readings or
        unbadged frames; only the portrait turning alive ends the episode (Codex late r1 #7)."""
        ports = (obs.portraits or {}).get(s) or []
        state = ports[i] if i < len(ports) else None
        badged = bool(state and state.get("badge"))
        if not self.dead[s][i].state:
            self._badge_since[s][i] = None  # alive (or unknown): a later hold is a new one
            return dead_now
        if dead_now or not badged:
            return dead_now
        since = self._badge_since[s][i]
        if since is None:
            since = self._badge_since[s][i] = t
        end = self.extras.episode_end[s][i]
        return t - since < BADGE_HOLD_MAX_S and (end is None or t < end)

    def _misread(self, s: str, i: int) -> None:
        """A dead reading D38 rules out: the portrait is alive, and until the classifier reads
        it alive once, only a ticking countdown can make it dead (Codex week-52 r1 #7)."""
        self.dead[s][i].state = False
        self.dead[s][i].break_run()
        self._misread_hold[s][i] = True

    def _classifier_stuck(self, s: str, i: int, t: int, rated_dead: bool, ticking: bool) -> bool:
        """Count one reading of portrait `s`/`i`, once per second of game time (a pause
        freezes the countdown, so it must not count as unbacked dead time, Codex week-52 r1
        #4); True once its classifier is set aside (`STUCK_*`), for the rest of the match."""
        tally = self._slot_tally[s][i]
        if self._slot_tally_t[s][i] is not None and t <= self._slot_tally_t[s][i]:
            return self._classifier_off[s][i]
        self._slot_tally_t[s][i] = t
        tally[0] += 1
        tally[1] += rated_dead
        tally[2] += rated_dead and ticking
        if not self._classifier_off[s][i] and tally[0] >= STUCK_MIN_READS:
            n, dead, backed = tally
            if dead >= STUCK_DEAD_SHARE * n and backed < STUCK_COUNTDOWN_SHARE * dead:
                self._classifier_off[s][i] = True
        return self._classifier_off[s][i]

    def _feed_reliable(self) -> bool:
        h = self._witness_hist
        return any(h) and sum(h) / len(h) >= WITNESS_MIN_SHARE

    @staticmethod
    def _death_date(d: dict, witness: int | None) -> int:
        """The game time a death is dated: its kill line's start when the portrait was
        clearly late (an overlay on the portrait, 109111762 at 1742-1757 s), else the portrait
        time; never a time D38 rules out (Codex week-52 r2 C). One rule for settlement and
        emission (Codex week-52 r4 E)."""
        late = (
            witness is not None
            and d["first_t"] - witness > WITNESS_LATE_S
            and witness > NO_DEATH_BEFORE_S
        )
        return witness if late and witness is not None else d["first_t"]

    def _emit_death(self, d: dict, witness: int | None, unwitnessed: bool = False) -> Event:
        """Record one portrait death. Counted as a kill unless it is a revive or no kill
        line confirmed it while the feed was being read."""
        m = self.match
        assert m is not None
        blind = unwitnessed and not self._feed_reliable()
        if (witness is not None or unwitnessed) and not d["revive"]:
            # A real revive shows no kill line, so it says nothing about the feed (Codex
            # week-52 r1 #8).
            self._witness_hist.append(witness is not None)
        counted = witness is not None if d["revive"] else (not unwitnessed or blind)
        game_t = self._death_date(d, witness)
        # Decided after the result was recorded and dated after its final clock: it cannot
        # change the result's totals, so it is kept as uncertain evidence, not counted (Codex
        # week-52 r4 E).
        final_t = m.final_game_time_s
        # Only an accepted result bounds deaths: a voided one names no winner (Codex late r3 #1).
        accepted = m.end_read and m.winner is not None
        after_result = accepted and (final_t is None or game_t > final_t)
        counted = counted and not after_result
        e = self._emit(
            "death",
            f"slot:{d['screen']}:{d['slot']}",
            d["first_v"],
            game_t,
            other(d["faction"]),
            d["faction"],
            confidence=round(d["p"], 3),
            evidence={
                "screen": d["screen"],
                "slot": d["slot"],
                "p_dead": round(d["p"], 3),
                "first_dead_frame_s": d["first_v"],
                "portrait_game_time_s": d["first_t"],
                "confirmed_frame_s": d["v"],
                "time_is_upper_bound": d["unseen"],
                "rejuvenator_revive": d["revive"],
                "portrait_classifier_off": d.get("classifier_off", False),
                "feed_witness_game_time_s": witness,
                "no_feed_witness": unwitnessed,
                "feed_not_reliable": blind,
                "counted_as_kill": counted,
                "after_result": after_result,
            },
            status="confirmed" if counted and not d["unseen"] else "uncertain",
        )
        if e.status != "voided" and counted:
            m.kills[other(d["faction"])] += 1
        return e

    def _units(self, d: dict) -> list[tuple]:
        lo, hi = REVIVE_WITNESS_WINDOW_S if d["revive"] else WITNESS_WINDOW_S
        return self.extras.feed_units(
            d["faction"], d["first_t"], lo, hi, d["revive"], after=NO_DEATH_BEFORE_S
        )

    def _assign(self, deaths: list[dict]) -> dict[int, tuple]:
        """One-to-one assignment of kill-line capacity to the deaths waiting for it, all at
        once (Codex week-52 r2 A, B). Ordinary deaths first: as many as possible get a unit,
        then the smallest time gaps; within one line event, its own line (`fresh`, whose
        start a death may take) goes to the closest of them. Then revives, on the own line of
        events no ordinary death holds: one line never confirms a revive and an ordinary
        death, whichever is decided first (Codex week-52 r3 #1). Returns, by index into
        `deaths`, (line event, start offset, fresh); absent: none."""
        if not deaths:
            return {}
        out: dict[int, tuple] = {}
        ordinary = [r for r, d in enumerate(deaths) if not d["revive"]]
        held: set[int] = set()  # id() of events an ordinary death holds, this call only
        picks = self._solve([deaths[r] for r in ordinary])
        by_event: dict[int, list[tuple[int, float]]] = {}
        events: dict[int, object] = {}
        for k, (ev, off) in picks.items():
            by_event.setdefault(id(ev), []).append((ordinary[k], off))
            events[id(ev)] = ev
        for key, rows in by_event.items():
            ev = events[key]
            held.add(key)
            rows.sort(key=lambda x: (abs(x[1]), deaths[x[0]]["first_t"], x[0]))
            fresh_left = not ev.fresh_used  # type: ignore[attr-defined]
            for n, (r, off) in enumerate(rows):
                out[r] = (ev, off, fresh_left and n == 0)
        revives = [r for r, d in enumerate(deaths) if d["revive"]]
        picks = self._solve([deaths[r] for r in revives], exclude=held)
        for k, (ev, off) in picks.items():
            out[revives[k]] = (ev, off, True)
        return out

    def _solve(self, deaths: list[dict], exclude: set[int] | None = None) -> dict[int, tuple]:
        """Maximum assignment of `deaths` to line units, then least total gap: by index,
        (event, offset)."""
        if not deaths:
            return {}
        units: list[tuple] = []  # (event, n-th unit of it)
        options: list[dict[int, float]] = []
        for d in deaths:
            mine: dict[int, float] = {}
            seen: dict[int, int] = {}
            for ev, off, _ in self._units(d):
                if exclude and id(ev) in exclude:
                    continue
                k = seen.get(id(ev), 0)
                seen[id(ev)] = k + 1
                key = next((n for n, u in enumerate(units) if u[0] is ev and u[1] == k), None)
                if key is None:
                    units.append((ev, k))
                    key = len(units) - 1
                mine[key] = abs(off)
            options.append(mine)
        if not units:
            return {}
        from scipy.optimize import linear_sum_assignment

        big = 1e6
        n, m = len(deaths), len(units)
        cost = [[big] * (m + n) for _ in range(n)]
        for r, d in enumerate(deaths):
            for key, gap in options[r].items():
                cost[r][key] = gap
            cost[r][m + r] = UNMATCHED_REVIVE_COST if d["revive"] else UNMATCHED_DEATH_COST
        rows, cols = linear_sum_assignment(cost)
        out = {}
        for r, c in zip(rows, cols, strict=True):
            if c < m and cost[r][c] < big:
                ev = units[c][0]
                out[int(r)] = (ev, ev.first_seen - deaths[r]["first_t"])
        return out

    def _use(self, d: dict, pick: tuple | None) -> int | None:
        if pick is None:
            return None
        ev, _, fresh = pick
        return self.extras.use_line(ev, fresh, d["first_t"], revive=d["revive"])

    def _resolve_witnesses(self, t: int) -> list[Event]:
        """Emit the deaths whose kill line is decided. An ordinary death takes a line that
        starts at most `NEAR_S` before it at once; an earlier one only after `NEAR_WAIT_S`
        (its own may not be confirmed yet); none after `WITNESS_WAIT_S`. A revive decides
        after `WITNESS_WAIT_S`, and not before an ordinary death that could still use its
        line would have been confirmed. While a line that could serve a waiting death of a
        side is read but not yet confirmed, that side's deaths wait for it, up to
        `PENDING_LINE_GRACE_S` past their deadline (Codex week-52 r3 #2). The assignment is
        made again on every frame, so a line stays reserved for the death it suits best
        until that death is decided."""
        out: list[Event] = []
        ready = [d for d in self._deferred if t >= self._death_date(d[0], d[1])]
        self._deferred = [d for d in self._deferred if t < self._death_date(d[0], d[1])]
        for d, w, unwitnessed in ready:
            out.append(self._emit_death(d, witness=w, unwitnessed=unwitnessed))
        # The clock stepped back: wait until it reaches the death again, so no event is
        # dated after the current time (Codex week-40 r1 #4, #8).
        live = [d for d in self._awaiting_witness if t >= d["first_t"]]
        later = [d for d in self._awaiting_witness if t < d["first_t"]]
        chosen = self._assign(live)
        pending = {f: self.extras.pending_lines(f, after=NO_DEATH_BEFORE_S) for f in FACTIONS}

        def serves(start: float, d: dict) -> bool:
            lo, hi = REVIVE_WITNESS_WINDOW_S if d["revive"] else WITNESS_WINDOW_S
            return lo <= start - d["first_t"] <= hi

        held = {
            f: any(serves(x, d) for x in pending[f] for d in live if d["faction"] == f)
            for f in FACTIONS
        }
        waiting = []
        for r, d in enumerate(live):
            age = t - d["first_t"]
            pick = chosen.get(r)
            hold = held[d["faction"]]
            deadline = WITNESS_WAIT_S + (PENDING_LINE_GRACE_S if hold else 0)
            if d["revive"]:
                decide = age >= deadline
                if pick is not None:
                    # Its line could still go to an ordinary death starting up to
                    # -WITNESS_WINDOW_S[0] after it, seen once that death is confirmed.
                    free_at = pick[0].first_seen - WITNESS_WINDOW_S[0] + PORTRAIT_CONFIRM_LAG_S
                    decide = decide and t >= free_at
            elif pick is not None and not hold:
                decide = pick[1] >= -NEAR_S or age >= NEAR_WAIT_S
            else:
                decide = age >= deadline
            if not decide:
                waiting.append(d)
                continue
            w = self._use(d, pick)
            out.append(self._emit_death(d, witness=w, unwitnessed=w is None))
        self._awaiting_witness = waiting + later
        return out

    def _settle_pending(self, t: int | None = None) -> list[Event]:
        """Decide every death waiting for a kill line on the lines seen so far: at the match
        result, a coverage break, a change of match or the end of the recording. With `t`
        (the current or last accepted clock), a death dated after it is decided now but
        published only once the clock reaches it (Codex week-52 r2 E, r3 #6); without, every
        decided death is published."""
        out = []
        pending = self._awaiting_witness
        chosen = self._assign(pending)
        for r, d in enumerate(pending):
            w = self._use(d, chosen.get(r))
            if t is not None and t < self._death_date(d, w):
                self._deferred.append((d, w, w is None))
            else:
                out.append(self._emit_death(d, witness=w, unwitnessed=w is None))
        self._awaiting_witness = []
        keep = []
        for d, w, unwitnessed in self._deferred:
            if t is not None and t < self._death_date(d, w):
                keep.append((d, w, unwitnessed))
            else:
                out.append(self._emit_death(d, witness=w, unwitnessed=unwitnessed))
        self._deferred = keep
        return out

    def finish(self) -> list[Event]:
        """The recording has ended: decide the deaths still waiting (Codex week-52 r2 E).
        Those dated after the last accepted clock are published too, but by `finish_tick`
        on a tick without a clock, never on a clocked one (Codex week-52 r3 #6)."""
        if self.match is None:
            return []
        return self._settle_pending()

    def finish_tick(self) -> Tick | None:
        """The end of the recording as its own tick, phase `finished` and no clock: the
        deaths `finish` decides, and the state and features after them (Codex week-52 r3
        #7). Earlier ticks are left as they were. None if nothing was ever processed."""
        obs = self._last_obs
        if obs is None:
            return None
        events = self.finish()
        m = self.match
        t_last = self._last_live[0] if self._last_live is not None else None
        features = None
        sides_known = m is not None and m.amber_screen is not None and self._features_ok
        if sides_known and t_last is not None:
            # The model's inputs at the last accepted clock, counting every settled death;
            # none if the last tick offered none (sides in doubt, Codex week-52 r4 I).
            features = self.features(t_last)
        return self._tick(obs, "finished", ClockDecision("finished", None), events, None, features)

    def apply_structure_events(
        self, destroyed: list[tuple[str, float]], game_time_s: int | None
    ) -> list[Event]:
        """Record structures the minimap tracker declared destroyed: (key, video time), where
        key is `<owner faction>:<kind>:<lane or index>`."""
        m = self.match
        out: list[Event] = []
        if m is None:
            return out
        for key, video_time_s in destroyed:
            owner, kind = key.split(":")[0], key.split(":")[1]
            e = self._emit(
                "objective",
                key,
                video_time_s,
                game_time_s,
                other(owner),
                owner,
                0.9,
                {"minimap_key": key, "game_time_is": "when the absence was confirmed"},
            )
            if e.status != "voided":
                m.structures_lost[owner][kind] = m.structures_lost[owner].get(kind, 0) + 1
            out.append(e)
        return out

    def _postgame(self, obs: HudObservation) -> list[Event]:
        """The scoreboard header names the winner. It is believed after two agreeing reads
        that carry the current match's ID and a faction colour for the winning half."""
        pg, m = obs.postgame, self.match
        if pg is None or m is None or m.end_read:
            return []
        winner = (pg.get("faction") or {}).get(pg.get("winner_screen"))
        if winner not in FACTIONS or pg.get("match_id") is None:
            return []
        if m.match_id is not None and pg["match_id"] != m.match_id:
            return []  # the scoreboard of another game
        if pg["match_id"] in self.finished_ids or pg["match_id"] in self.ended_scoreboards:
            # A finished game's scoreboard shown again (Codex late r7 #2), or one whose result
            # was read and voided: it never replaces that result's evidence (r8 #3).
            return []
        self._postgame_votes.add((pg["match_id"], winner))
        lead = self._postgame_votes.leader()
        if lead is None or lead[1] < 2 or lead[0] != (pg["match_id"], winner):
            return []
        # Cross-check: the winning team's name on the scoreboard against this game's sides.
        name = (pg.get("names") or {}).get(pg["winner_screen"])
        known = m.names.get(winner)
        agrees = None
        if name and known:
            agrees = normalize_name(name) == normalize_name(known)
        factions = pg.get("faction") or {}
        kills = {
            factions[s]: k
            for s, k in (pg.get("kills") or {}).items()
            if factions.get(s) in FACTIONS
        }
        # Deaths still waiting, or deferred past a clock step back, are decided before the
        # result records the engine's totals, up to the final game time when it is known
        # (Codex week-52 r3 #5).
        final_t = pg.get("game_time_s")
        if final_t is None and self._last_live is not None:
            final_t = self._last_live[0]
        m.scoreboard_match_id = pg["match_id"]
        # A result the operator voided is no result: it decides and bounds no death; deaths
        # still waiting keep waiting (Codex late r3 #1).
        voided = self._end_voided(obs.video_time_s)
        settled = [] if voided else self._settle_pending(final_t)
        e = self._emit(
            "match_end",
            "match",
            obs.video_time_s,
            pg.get("game_time_s"),
            winner,
            other(winner),
            1.0 if agrees is not False else 0.5,
            {
                "scoreboard": pg,
                "winner_name_matches_side": agrees,
                "scoreboard_kills": kills,
                "engine_kills": dict(m.kills),
                "match_id_was_unconfirmed": m.match_id is None,
            },
            status="confirmed" if agrees is not False else "uncertain",
        )
        m.end_read = True
        self.ended_scoreboards.add(pg["match_id"])
        if e.status != "voided":  # a voided result names no winner
            m.winner, m.final_game_time_s = winner, pg.get("game_time_s")
            # Its final clock also bounds kills counted earlier (Codex late r1 #2); a voided
            # result bounds nothing (Codex late r2 #2).
            amended = self._uncount_after(final_t)
            if amended:
                e.evidence["engine_kills"] = dict(m.kills)
            settled += amended
        return [*settled, e]

    # --- main entry -----------------------------------------------------------------------

    def _tick(self, obs, phase, decision, events, t=None, features=None, new_match=False):
        events, self._carry = self._carry + events, []
        return Tick(
            obs.video_time_s,
            phase,
            decision,
            self.match,
            events,
            self._state(obs, phase, t),
            features,
            new_match,
        )

    def process(self, obs: HudObservation) -> Tick:
        self._last_obs = obs
        self._frame_n += 1
        if (obs.scene or {}).get("label") == "replay":
            # The replay banner is up (scene reader, banner score >= 0.6): a highlight. It
            # touches nothing: no draft, no result, no identity vote, no match start, no
            # clock (D27, Codex extras r2 #4).
            return self._tick(obs, "replay", ClockDecision("replay", None), [])
        if not obs.in_game and valid_draft(obs.draft):
            # Shown before a game: kept for the next match that starts, used once.
            self._last_draft = (obs.video_time_s, obs.draft)
        if not obs.in_game:
            events = self._postgame(obs) if obs.postgame else []
            # Deaths waiting for a kill line wait through a frame or two without the HUD;
            # they are settled at the result or once the HUD has been gone long enough to
            # break coverage (Codex week-40 r1 #8).
            last = self._last_live
            gone = last is not None and obs.video_time_s - last[1] >= GAP_BREAKS_KILLS_S
            if (self._awaiting_witness or self._deferred) and gone:
                # Published only up to the last accepted clock (Codex week-52 r3 #6).
                events = self._settle_pending(last[0]) + events
            phase = "post_game" if obs.postgame else "unknown"
            return self._tick(obs, phase, ClockDecision("no_reading", None), events)

        self._now_v = obs.video_time_s
        self._read_identity(obs)
        new_match = self._identify(obs)
        if self._hold is not None and not new_match:
            # A highlight or rerun of a finished game, or an ID that may be another game:
            # clock, sides, souls and deaths of the current game stay untouched.
            replay = self._hold == "replay"
            status = "replay" if replay else "pending"
            return self._tick(
                obs, "replay" if replay else "in_game", ClockDecision(status, None), []
            )
        m = self.match
        assert m is not None
        decision = self.clock.update(obs.video_time_s, obs.clock.value if obs.clock else None)
        read = self._frame_read
        if (
            read is not None
            and read[0] == obs.video_time_s
            and self.clock.on_candidate(obs.video_time_s, decision)
        ):
            key = self.clock.candidate_first_v
            if self._cand_ids is None or self._cand_ids[0] != key:
                self._cand_ids = (key, set())
            self._cand_ids[1].add(read[1])
        if decision.discontinuity == "reset" and not new_match and self._last_live is not None:
            # The game's ID, or for an unnamed game the ID its accepted scoreboard read. Only
            # an ID read on the restarted clock track itself, from its first frame, says the
            # same game is airing again: one read on the old track, or on a highlight before
            # the restart, does not (Codex late r6 #2, r7 #1).
            # An unnamed game's scoreboard ID counts only once its result is accepted (Codex
            # late r8 #2). The evidence is every ID read on the restarted track, across HUD
            # gaps, and only there: all of them must be this game's (r8 #1).
            own = m.match_id
            if own is None and m.winner is not None:
                own = m.scoreboard_match_id
            ids = self._cand_ids
            on_track = (
                ids[1] if ids is not None and ids[0] == self.clock.candidate_first_v else set()
            )
            # A misread that helped to name the game is a read of it (late r9 #5).
            on_track = {self._aliases.get(x, x) for x in on_track}
            if own is not None and on_track == {own}:
                # The clock started over while the screen kept showing this game's own ID:
                # the same game is being aired again. It is finished; what follows is a
                # replay until another ID appears.
                self.finished_ids.add(own)
                self._id_votes.reset()
                self._hold, self._hold_ok = "replay", 0
                return self._tick(obs, "replay", ClockDecision("replay", None), [])
            # No ID on screen says otherwise: a new game we cannot name yet. Its clock
            # track is the one just accepted.
            self._start_match(obs.video_time_s, None, keep_clock=True)
            self._id_votes.reset()
            self._last_read = None
            new_match = True
            m = self.match
        if decision.status == "replay" and not new_match:
            # The clock is behind the live track (a highlight, or a rerun not yet proven):
            # nothing on this frame belongs to the live game, the team names included.
            return self._tick(obs, "replay", decision, [])
        if m.winner is not None and not new_match:
            # The result is in (accepted, not voided): the game is over, and a HUD of it that
            # comes back changes nothing; another game is still found by its ID or a clock
            # reset above (Codex late r5 #2).
            return self._tick(obs, "post_game", ClockDecision("no_reading", None), [])
        m.last_video_time_s = obs.video_time_s
        sides_ok = self._update_sides(obs)
        if obs.clock is not None:
            self._conf["clock"] = obs.clock.confidence if decision.game_time_s is not None else 0.0

        events: list[Event] = []
        if new_match:
            events.append(
                self._emit(
                    "match_start",
                    "match",
                    obs.video_time_s,
                    decision.game_time_s,
                    None,
                    None,
                    1.0,
                    {"match_id": m.match_id},
                )
            )
        if decision.game_time_s is None:
            phase = "replay" if decision.status == "replay" else "in_game"
            last = self._last_live
            if (
                (self._awaiting_witness or self._deferred)
                and last is not None
                and obs.video_time_s - last[1] >= GAP_BREAKS_KILLS_S
            ):
                # No usable clock for long enough: waiting deaths are settled on what was
                # seen, up to the last accepted clock (Codex week-52 r4 I).
                events = self._settle_pending(last[0]) + events
            return self._tick(obs, phase, decision, events, new_match=new_match)

        t = decision.game_time_s
        if self._last_live is not None:
            gap_s = max(obs.video_time_s - self._last_live[1], 0.0)
            if gap_s >= GAP_BREAKS_KILLS_S:
                self._coverage_break(m, t)
        if decision.discontinuity == "forward_jump":
            self._coverage_break(m, t)
            events.append(
                self._emit(
                    "clock_discontinuity",
                    "clock",
                    obs.video_time_s,
                    t,
                    None,
                    None,
                    1.0,
                    {"jump_s": round(decision.jump_s, 1)},
                    status="uncertain",
                )
            )
        self._last_live = (t, obs.video_time_s)

        if sides_ok and m.amber_screen is not None:
            for s in SCREENS:
                faction = "amber" if s == m.amber_screen else "sapphire"
                self._update_souls(obs, s, faction, t)
            faction_of = {s: ("amber" if s == m.amber_screen else "sapphire") for s in SCREENS}
            for faction, ct in self.extras.update(obs, t, faction_of):
                n = len(self.extras.claims)
                events.append(
                    self._emit(
                        "mid_boss",
                        f"mid_boss:{n}",
                        obs.video_time_s,
                        ct,
                        faction,
                        other(faction),
                        0.8,
                        {"source": "Rejuvenator claim (banner or feed)"},
                    )
                )
            events += self._update_deaths(obs, t)
            self._conf["souls"] = self._souls_confidence(t)
            features = self.features(t)
        else:
            # Which side is which is in doubt on this frame: nothing is offered to the model.
            # Deaths already attributed still reach their deadlines on the advancing clock
            # (Codex week-52 r4 I); no new reading is admitted.
            features = None
            self._conf["souls"] = 0.0
            if self._awaiting_witness or self._deferred:
                events += self._resolve_witnesses(t)
        self._features_ok = features is not None

        phase = "paused" if decision.status == "paused" else "in_game"
        return self._tick(obs, phase, decision, events, t, features, new_match)

    def _update_souls(self, obs: HudObservation, screen: str, faction: str, t: int) -> None:
        players = obs.player_souls.get(screen, [])
        # The boxes accepted on this very frame: two frames can share a game second, and a box
        # accepted on the earlier one says nothing about this one (Codex late r1 #4).
        frame_boxes: list[float | None] = []
        for i, ps in enumerate(players):
            box = self.player_souls[screen][i]
            frame_boxes.append(box.value if box.update(ps.value, t) else None)
        ts = obs.team_souls.get(screen)
        if ts is None or ts.value is None:
            return
        values = [ps.value for ps in players]
        checked = len(values) == 6 and all(v is not None for v in values)
        if checked:
            low = sum(values)
            high = sum(v + (100 if v < 10000 else 1000) for v in values)
            below = min(SOULS_BELOW_BOXES, 1000 + 0.05 * low)
            if not (low - below <= ts.value <= high + SOULS_ABOVE_BOXES):
                return
        # Without all six boxes there is nothing to check the total against: it is taken
        # only as an ordinary step from the last trusted value, never on repetition alone.
        if self.souls[faction].update(ts.value, t, allow_repeat=checked):
            est = self._souls_estimate(faction, frame_boxes)
            self._souls_est[faction] = est
            self._souls_hist[faction][t] = est
            self._souls_checked[faction] = checked

    def _souls_estimate(self, faction: str, frame_boxes: list[float | None]) -> float:
        """The team's souls from its accepted total and, when they are finer, its six player
        boxes accepted on this frame (`frame_boxes`, None where a box was not accepted). The
        total is drawn in whole thousands at every size ("5k", "41k"), rounded down, so the
        true value lies in [shown, shown + 1000). A box
        is exact under 1000, rounded down to 100 up to 10k ("4.8k") and to 1000 above, so the
        six give [sum, sum of shown + step]. Where both hold, the middle of their overlap;
        otherwise the measured shown + 500 (`SOULS_SHOWN_FLOOR_MID`). Early in a game, while
        every player is under 10k, the boxes narrow the range from 1000 to at most 600
        (docs/reports/souls.md)."""
        shown = float(self.souls[faction].value)  # type: ignore[arg-type]
        own = shown + SOULS_SHOWN_FLOOR_MID
        boxes = frame_boxes
        if len(boxes) != 6 or any(v is None for v in boxes):
            return own
        lo = sum(boxes)  # type: ignore[arg-type]
        hi = sum(v + _box_step(v) for v in boxes)  # type: ignore[operator]
        if hi - lo >= 1000:
            return own  # the boxes are no finer than the total
        a, b = max(lo, shown), min(hi, shown + 1000)
        return (a + b) / 2 if a <= b and a < shown + 1000 else own

    # --- derived values -------------------------------------------------------------------

    def _souls_fresh(self, faction: str, t: int) -> bool:
        team = self.souls[faction]
        return (
            team.value is not None
            and team.time is not None
            and 0 <= t - team.time <= (SOULS_FRESH_S)
        )

    def _souls_confidence(self, t: int) -> float:
        """1.0 when both totals are fresh and agreed with their player boxes, 0.7 when a
        total could not be cross-checked, 0 when a total is stale or missing."""
        scores = []
        for faction in FACTIONS:
            if not self._souls_fresh(faction, t):
                scores.append(0.0)
            else:
                scores.append(1.0 if self._souls_checked[faction] else 0.7)
        return min(scores)

    def _alive(self, faction: str) -> int | None:
        screen = self._screen_of(faction)
        if screen is None:
            return None
        now = self._now_v
        for seen in self._slot_seen_v[screen]:
            if seen is None or (now is not None and now - seen >= GAP_BREAKS_KILLS_S):
                return None  # a portrait not read lately: the count would be a guess
        states = [d.state for d in self.dead[screen]]
        if any(s is None for s in states):
            return None
        if any(n < PORTRAIT_RECONFIRM_READS for n in self._slot_reads[screen]):
            return None  # just back from a break: the old state is not confirmed yet
        return 6 - sum(bool(s) for s in states)

    def context(self) -> dict:
        """Contract 6.1 pre-game context for the current match, from the broadcast."""
        m = self.match
        if m is None:
            return {}
        screen_of = {f: s for f in FACTIONS if (s := self._screen_of(f)) is not None}
        ctx = self.extras.context(screen_of)
        teams = [m.team_ids.get(f) for f in FACTIONS]
        # Team identity only when it is not disputed (Codex extras r1 #10).
        if m.side_status != "conflict" and all(teams) and teams[0] != teams[1]:
            ctx["amber_team"], ctx["sapphire_team"] = teams
        return ctx

    def _soul_distribution(self, faction: str, t: int) -> tuple[float | None, float | None]:
        """Contract 6.2: the richest player's share of the team's souls and the standard
        deviation of the six, from the player boxes. Only when all six were accepted within
        `SOULS_FRESH_S` and agree with the team total. Boxes are exact under 1000, rounded
        down to 100 up to 10k ("4.8k") and to 1000 above ("12k"); each is taken at the
        middle of its range."""
        screen = self._screen_of(faction)
        if screen is None:
            return None, None
        raw = []
        for box in self.player_souls[screen]:
            if box.value is None or box.time is None or not 0 <= t - box.time <= SOULS_FRESH_S:
                return None, None
            raw.append(box.value)
        # The six must agree with a fresh trusted team total, as in `_update_souls`: one
        # misread box (600 read as 9000, Codex extras r1 #7) would distort both values.
        team = self.souls[faction]
        if not self._souls_fresh(faction, t) or team.value is None:
            return None, None
        low, high = sum(raw), sum(v + _box_step(v) for v in raw)
        below = min(SOULS_BELOW_BOXES, 1000 + 0.05 * low)
        if not low - below <= team.value <= high + SOULS_ABOVE_BOXES:
            return None, None
        values = [v + _box_step(v) / 2 for v in raw]
        total = sum(values)
        mean = total / 6
        spread = (sum((v - mean) ** 2 for v in values) / 6) ** 0.5
        return round(max(values) / total, 4), round(spread, 1)

    def _souls_180(self, faction: str, t: int) -> float | None:
        """Souls gained over the span the training snapshots use at this time (180 s, or
        300 s after `SOULS_RATE_LONG_AFTER_S`), scaled to exactly 180 s. Only values at or
        before `t` count: after the clock steps back, later ones are not known yet (Codex late
        r1 #6). Within the first span the baseline is 0 souls at 0:00, as the first training
        snapshot's is (`ml.features.state_at`: its gain equals its souls; Codex late r1 #5)."""
        hist = self._souls_hist[faction]
        if not self._souls_fresh(faction, t):
            return None
        known = [ht for ht in hist if ht <= t]
        if not known:
            return None
        now_t = max(known)
        if now_t <= 0:
            return None
        span = SOULS_RATE_SPANS[now_t > SOULS_RATE_LONG_AFTER_S]
        if now_t <= span:
            return hist[now_t] * 180.0 / now_t
        earlier = [ht for ht in known if ht < now_t]
        if not earlier:
            return None
        base_t = min(earlier, key=lambda ht: abs(ht - (now_t - span)))
        if abs(base_t - (now_t - span)) > 15:
            return None
        return (hist[now_t] - hist[base_t]) * 180.0 / (now_t - base_t)

    def features(self, t: int) -> dict[str, float | None]:
        """Model input as of game time `t` (contract section 2). Unknown stays None."""
        m = self.match
        assert m is not None
        f: dict[str, float | None] = {"game_time_s": float(t)}
        # Kills are stated only while every portrait is being read: before the first
        # reading and during a dropout the count could be missing a death.
        covered = all(self._alive(f) is not None for f in FACTIONS)
        # A death dated after `t` (the clock stepped back) is not known at `t` (Codex week-40
        # r1 #4).
        future = {
            fa: sum(1 for e in m.events if _counted_kill(e) and e.side == fa and e.game_time_s > t)
            for fa in FACTIONS
        }
        if not m.kills_complete and self._window_gap_t is None:
            self._window_gap_t = t  # e.g. after a side flip: recovery starts here
        window_ok = covered and (
            m.kills_complete
            or (self._window_gap_t is not None and t - self._window_gap_t >= KILL_WINDOW_S)
        )
        for faction in FACTIONS:
            fresh = self._souls_fresh(faction, t)
            f[f"{faction}_souls"] = self._souls_est[faction] if fresh else None
            f[f"{faction}_kills"] = (
                float(m.kills[faction] - future[faction]) if m.kills_complete and covered else None
            )
            recent = sum(
                1
                for e in m.events
                if _counted_kill(e) and e.side == faction and t - KILL_WINDOW_S < e.game_time_s <= t  # type: ignore[operator]
            )
            f[f"{faction}_kills_180s"] = float(recent) if window_ok else None
            alive = self._alive(faction)
            f[f"{faction}_alive"] = float(alive) if alive is not None else None
            f[f"{faction}_souls_180s"] = self._souls_180(faction, t)
            share, spread = self._soul_distribution(faction, t)
            f[f"{faction}_souls_top_share"] = share
            f[f"{faction}_souls_spread"] = spread
            lost = self._structures_lost_at(faction, t)
            obj = self._structures_known_at(t)
            f[f"{faction}_guardians_lost"] = float(lost.get("guardian", 0)) if obj else None
            f[f"{faction}_walkers_lost"] = float(lost.get("walker", 0)) if obj else None
            f[f"{faction}_base_lost"] = (
                float(lost.get("base_guardian", 0) + lost.get("shrine", 0)) if obj else None
            )
            f[f"{faction}_mid_boss"] = (
                float(
                    sum(
                        e.type == "mid_boss"
                        and e.status != "voided"
                        and e.side == faction
                        and e.game_time_s is not None
                        and e.game_time_s <= t
                        for e in m.events
                    )
                )
                if self.extras.mid_boss_known(t)
                else None
            )
            screen = self._screen_of(faction)
            dead = [d.state for d in self.dead[screen]] if screen else [None] * 6
            f[f"{faction}_dead_s"] = (
                self.extras.dead_s(screen, dead, t) if screen and covered else None
            )
            f[f"{faction}_rejuv_active"] = self.extras.rejuv_active(screen, t) if screen else None
        return f

    def _structures_lost_at(self, faction: str, t: int | None) -> dict[str, int]:
        """`structures_lost` of `faction` as known at game time `t`: losses confirmed after
        `t` (the clock stepped back) are left out, as kills are (Codex late r5 #6). Losses
        counted at a late join have no event and stay."""
        m = self.match
        assert m is not None
        lost = dict(m.structures_lost[faction])
        if t is None:
            return lost
        for e in m.events:
            if (
                e.type == "objective"
                and e.status != "voided"
                and e.affected_side == faction
                and e.game_time_s is not None
                and e.game_time_s > t
            ):
                kind = e.subject.split(":")[1]
                lost[kind] = max(lost.get(kind, 0) - 1, 0)
        return lost

    def _structures_known_at(self, t: int | None) -> bool:
        """Structure counts are stated at `t` only if known and, as of `t`, in lane order on
        both sides: D37's guard applied to the clock-filtered counts (Codex late r6 #4)."""
        from dlns_live.engine.structures import out_of_order

        m = self.match
        assert m is not None
        if not m.objectives_observed:
            return False
        return not any(out_of_order(self._structures_lost_at(f, t)) for f in FACTIONS)

    def _uncount_after(self, final_t: int | None) -> list[Event]:
        """Kills counted earlier but dated after the result's final clock (the clock stepped
        back after they were counted) leave the totals and stay as uncertain evidence, as a
        death decided after the result does (Codex late r1 #2). Returns the amended events,
        to be stored again under the same IDs."""
        m = self.match
        if m is None or final_t is None:
            return []
        amended = []
        for e in m.events:
            if (
                e.type != "death"
                or e.status == "voided"
                or e.game_time_s is None
                or e.game_time_s <= final_t
                or e.evidence.get("after_result")
            ):
                continue
            # A counted kill leaves the totals; a revive (not counted) is excluded too, so it
            # is not published either (Codex late r5 #5).
            if _counted_kill(e) and e.side in m.kills:
                m.kills[e.side] -= 1
            e.evidence = {**e.evidence, "counted_as_kill": False, "after_result": True}
            e.status = "uncertain"
            amended.append(e)
        return amended

    def _state(self, obs: HudObservation, phase: str, t: int | None) -> dict:
        """Contract section 4, without `win_probability`, `health` and `wall_time`, which the
        pipeline adds."""
        m = self.match
        sides: dict[str, Any] = {}

        def known(e: Event) -> bool:
            # A death dated after the clock (it stepped back) is not shown yet, as in the
            # features (Codex week-52 r4 H). With no clock (the end of a recording) all are.
            return t is None or e.game_time_s is None or e.game_time_s <= t

        future = {
            fa: sum(1 for e in m.events if _counted_kill(e) and e.side == fa and not known(e))
            if m is not None
            else 0
            for fa in FACTIONS
        }
        for faction in FACTIONS:
            if m is None:
                sides[faction] = None
                continue
            fresh = t is not None and self._souls_fresh(faction, t)
            sides[faction] = {
                "team_name": m.names[faction],
                "team_id": m.team_ids[faction],
                "screen": self._screen_of(faction),
                "souls": self.souls[faction].value if fresh or t is None else None,
                "kills": m.kills[faction] - future[faction],
                "kills_complete": m.kills_complete,
                "kills_assume_no_death_before_s": (
                    NO_DEATH_BEFORE_S if m.assumes_no_early_death else None
                ),
                "alive": self._alive(faction),
                "structures_lost": self._structures_lost_at(faction, t)
                if self._structures_known_at(t)
                else None,
            }
        recent = []
        if m is not None:
            shown = [
                e
                for e in m.events
                if e.type == "objective"
                or (
                    e.type == "death"
                    # Excluded by the result's final clock: neither a kill nor a revive
                    # (Codex late r2 #4); its uncertain evidence stays stored.
                    and not e.evidence.get("after_result")
                    and (
                        e.evidence.get("counted_as_kill", True)
                        or e.evidence.get("rejuvenator_revive")
                    )
                )
            ]
            for e in [e for e in shown if e.status != "voided" and known(e)][-5:]:
                # A death undone by a Rejuvenator credit is published as a revive, never as
                # a kill (Codex extras r2 #6); its side is the side that was revived.
                # A revive a kill line confirmed is counted, so it is published as the kill
                # (Codex week-52 r1 #6); the revive guess stays in its evidence.
                ev = e.evidence or {}
                revive = (
                    e.type == "death"
                    and bool(ev.get("rejuvenator_revive"))
                    and not ev.get("counted_as_kill", True)
                )
                recent.append(
                    {
                        "event_id": e.event_id,
                        "type": "revive" if revive else ("kill" if e.type == "death" else e.type),
                        "game_time_s": e.game_time_s,
                        "side": e.affected_side if revive else e.side,
                        "victim_side": None if revive else e.affected_side,
                        "subject": e.subject,
                        "confidence": e.confidence,
                        "status": e.status,
                    }
                )
        return {
            "schema": "dlns-live/state/1",
            "source_id": self.source_id,
            "video_time_s": obs.video_time_s,
            "phase": phase,
            "match_id": m.match_id if m else None,
            "match_key": m.match_key if m else None,
            "side_status": m.side_status if m else None,
            "winner": m.winner if m else None,
            "game_time_s": t,
            "sides": sides,
            "confidence": dict(self._conf),
            "recent_events": recent,
        }
