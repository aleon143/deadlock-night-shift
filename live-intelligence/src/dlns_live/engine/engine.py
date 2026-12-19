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
from dlns_live.engine.filters import DebouncedFlag, ValueFilter, Voter
from dlns_live.vision.hud import SCREENS, HudObservation
from dlns_live.vision.parse import normalize_name

FACTIONS = ("amber", "sapphire")
DEAD_P = 0.5
GAP_BREAKS_KILLS_S = 12.0  # an unobserved stretch this long can hide a whole death
MATCH_ID_MIN_VOTES = 3
MATCH_ID_MIN_SHARE = 0.6
UNREGISTERED_MIN_VOTES = 5
UNREGISTERED_MIN_SHARE = 0.8
HUD_GAP_RESETS_ID_VOTES_S = 20.0  # after a break the next game may be a different match
SOULS_FRESH_S = 15  # a team total older than this is not a current observation
KILL_WINDOW_S = 180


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
    segment_id: str = ""  # immutable: source and first frame; event IDs hang off this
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
    unobserved_s: float = 0.0
    events: list[Event] = field(default_factory=list)
    structures_lost: dict[str, dict[str, int]] = field(
        default_factory=lambda: {f: {} for f in FACTIONS}
    )
    objectives_observed: bool = False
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
        self._id_recent: deque[int] = deque(maxlen=2)  # the last two match IDs read
        self._id_seen: deque[tuple[int, float]] = deque(maxlen=12)  # (ID, video time) read
        self._last_hud_v: float | None = None
        self._postgame_votes = Voter(4)
        self._faction_votes = {s: Voter(30) for s in SCREENS}
        self._name_votes = {s: Voter(30) for s in SCREENS}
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
        self._souls_checked = {f: False for f in FACTIONS}

    def _reset_trackers(self) -> None:
        self._reset_screen_trackers()
        self._last_live: tuple[int, float] | None = None  # (game time, video time)
        self._last_portraits_v: float | None = None
        self._gap_end_v: float | None = None  # first frame after an unobserved stretch
        self._window_gap_t: int | None = None  # game time when kill coverage last resumed
        self._ordinals: Counter = Counter()
        self._conf = {"clock": 0.0, "souls": 0.0, "match_id": 0.0}

    def _start_match(
        self, video_time_s: float, match_id: int | None, *, keep_clock: bool = False
    ) -> None:
        if self.match is not None and self.match.match_id is not None:
            self.finished_ids.add(self.match.match_id)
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
            segment_id=f"{self.source_id}@{round(video_time_s * 1000)}",
            match_id=match_id,
        )

    # --- identification -------------------------------------------------------------------

    @property
    def quarantined(self) -> bool:
        """The screen shows the ID of a game already finished in this source: a highlight or
        rerun of it. Nothing on such a frame may touch the current game."""
        return (
            len(self._id_recent) == 2
            and self._id_recent[0] == self._id_recent[1]
            and self._id_recent[0] in self.finished_ids
        )

    @property
    def identity_settled(self) -> bool:
        """The current game's match ID is confirmed and is what the screen showed last.
        While this is False the pipeline reads the match ID on every frame."""
        lead = self._id_votes.leader()
        return (
            self.match is not None
            and self.match.match_id is not None
            and lead is not None
            and lead[0] == self.match.match_id
            and lead[1] >= MATCH_ID_MIN_VOTES
            and (not self._id_recent or self._id_recent[-1] == self.match.match_id)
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
        if not known and n >= UNREGISTERED_MIN_VOTES and share >= UNREGISTERED_MIN_SHARE:
            return int(value), False, share
        return None

    def _read_identity(self, obs: HudObservation) -> None:
        if (
            self._last_hud_v is not None
            and obs.video_time_s - self._last_hud_v > HUD_GAP_RESETS_ID_VOTES_S
        ):
            self._id_votes.reset()  # votes from before the break say nothing about this game
            self._id_recent.clear()
            self._id_seen.clear()
        self._last_hud_v = obs.video_time_s
        if obs.match_id is not None and obs.match_id.value is not None:
            self._id_votes.add(obs.match_id.value)
            self._id_recent.append(obs.match_id.value)
            self._id_seen.append((obs.match_id.value, obs.video_time_s))

    def _identify(self, obs: HudObservation) -> bool:
        """Update match identity from this frame. Returns True if a new match started."""
        confirmed = self._confirmed_match_id(obs.video_time_s)
        started = False
        if confirmed is not None:
            match_id, known, share = confirmed
            self._conf["match_id"] = share
            if self.match is None:
                self._start_match(obs.video_time_s, match_id)
                started = True
            elif self.match.match_id is None:
                # Attach the ID to the game already being tracked: same game, now named.
                self.match.match_id = match_id
                self.match.match_key = f"{self.source_id}#{match_id}"
                for e in self.match.events:
                    e.match_key = self.match.match_key
            elif self.match.match_id != match_id and match_id not in self.finished_ids:
                # The game began when its ID was first read, some frames before the votes
                # sufficed. Nothing was applied to the old game meanwhile only if its clock
                # did not continue; the frames in between belong to the new one.
                first = min(
                    (v for value, v in self._id_seen if value == match_id),
                    default=obs.video_time_s,
                )
                self._start_match(first, match_id)
                started = True
            if self.match.match_id == match_id:
                self.match.registry_known = known
        elif self.match is None:
            self._start_match(obs.video_time_s, None)
            started = True
        return started

    def _screen_of(self, faction: str) -> str | None:
        m = self.match
        if m is None or m.amber_screen is None:
            return None
        if faction == "amber":
            return m.amber_screen
        return "right" if m.amber_screen == "left" else "left"

    def _update_sides(self, obs: HudObservation) -> bool:
        """Vote on factions and names. Returns False when this frame's bar colours contradict
        the established mapping: the caller then applies nothing faction-dependent from it."""
        m = self.match
        assert m is not None
        for s in SCREENS:
            self._faction_votes[s].add(obs.bar_faction.get(s))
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
            m.kills_complete = False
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
        return obs.bar_faction.get("left") == left_faction

    # --- events ---------------------------------------------------------------------------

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
        self._ordinals[(type_, subject)] += 1
        # The ID hangs off the segment (source and first frame), not the match key: the key
        # changes when the match ID is confirmed late or corrected, the segment does not.
        raw = f"{m.segment_id}|{type_}|{subject}|{self._ordinals[(type_, subject)]}"
        event_id = hashlib.sha1(raw.encode()).hexdigest()[:16]
        if event_id in self.voided:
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

    def _coverage_break(self, m: MatchState, video_time_s: float, game_time_s: int) -> None:
        """A stretch went unobserved: a whole death may be missing from the count."""
        m.kills_complete = False
        self._gap_end_v = video_time_s
        self._window_gap_t = game_time_s
        for flags in self.dead.values():
            for flag in flags:
                flag.break_run()

    def _update_deaths(self, obs: HudObservation, game_time_s: int) -> list[Event]:
        m = self.match
        assert m is not None and m.amber_screen is not None
        out: list[Event] = []
        probs_by_screen = obs.player_dead_p or {}
        if not all(probs_by_screen.get(s) for s in SCREENS):
            return out  # portraits were not read on this frame: coverage is not extended
        last = self._last_portraits_v
        if last is None:
            if game_time_s > GAP_BREAKS_KILLS_S:
                m.unobserved_s += game_time_s
                self._coverage_break(m, obs.video_time_s, game_time_s)
        elif obs.video_time_s - last >= GAP_BREAKS_KILLS_S:
            m.unobserved_s += obs.video_time_s - last
            self._coverage_break(m, obs.video_time_s, game_time_s)
        self._last_portraits_v = obs.video_time_s
        for s in SCREENS:
            faction = "amber" if s == m.amber_screen else "sapphire"
            for i, p in enumerate(probs_by_screen[s]):
                if p is None:
                    continue
                change = self.dead[s][i].update(p >= DEAD_P, (obs.video_time_s, game_time_s))
                if change is None or not change[0]:
                    continue
                if change[2]:
                    # Dead on the first frames ever seen of this slot: that death was never
                    # observed, so the count is short by at least one.
                    m.kills_complete = False
                    self._window_gap_t = game_time_s
                    continue
                first_v, first_t = change[1]
                # Already dead on the first frame after a break: the death happened unseen.
                unseen = self._gap_end_v is not None and first_v <= self._gap_end_v
                e = self._emit(
                    "death",
                    f"slot:{s}:{i}",
                    first_v,
                    first_t,
                    other(faction),
                    faction,
                    confidence=round(float(p), 3),
                    evidence={
                        "screen": s,
                        "slot": i,
                        "p_dead": round(float(p), 3),
                        "first_dead_frame_s": first_v,
                        "confirmed_frame_s": obs.video_time_s,
                        "time_is_upper_bound": unseen,
                    },
                    status="uncertain" if unseen else "confirmed",
                )
                if e.status != "voided":
                    m.kills[other(faction)] += 1
                out.append(e)
        return out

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
        if pg is None or m is None or m.winner is not None:
            return []
        winner = (pg.get("faction") or {}).get(pg.get("winner_screen"))
        if winner not in FACTIONS or pg.get("match_id") is None:
            return []
        if m.match_id is not None and pg["match_id"] != m.match_id:
            return []  # the scoreboard of another game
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
        m.winner, m.final_game_time_s = winner, pg.get("game_time_s")
        factions = pg.get("faction") or {}
        kills = {
            factions[s]: k
            for s, k in (pg.get("kills") or {}).items()
            if factions.get(s) in FACTIONS
        }
        return [
            self._emit(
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
        ]

    # --- main entry -----------------------------------------------------------------------

    def _tick(self, obs, phase, decision, events, t=None, features=None, new_match=False):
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
        if not obs.in_game:
            events = self._postgame(obs) if obs.postgame else []
            phase = "post_game" if obs.postgame else "unknown"
            return self._tick(obs, phase, ClockDecision("no_reading", None), events)

        self._read_identity(obs)
        if self.quarantined:
            # A highlight of a finished game: clock, sides, souls and deaths stay untouched.
            return self._tick(obs, "replay", ClockDecision("replay", None), [])

        new_match = self._identify(obs)
        m = self.match
        assert m is not None
        decision = self.clock.update(obs.video_time_s, obs.clock.value if obs.clock else None)
        if decision.discontinuity == "reset" and not new_match and self._last_live is not None:
            # The clock restarted and stayed restarted with no new match ID on screen: a
            # new game we cannot name yet. Its clock track is the one just accepted.
            self._start_match(obs.video_time_s, None, keep_clock=True)
            self._id_votes.reset()
            self._id_recent.clear()
            self._id_seen.clear()
            new_match = True
            m = self.match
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
            return self._tick(obs, phase, decision, events, new_match=new_match)

        t = decision.game_time_s
        if self._last_live is not None:
            gap_s = max(obs.video_time_s - self._last_live[1], 0.0)
            if gap_s >= GAP_BREAKS_KILLS_S:
                m.unobserved_s += gap_s
                self._coverage_break(m, obs.video_time_s, t)
        if decision.discontinuity == "forward_jump":
            self._coverage_break(m, obs.video_time_s, t)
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
            events += self._update_deaths(obs, t)
            self._conf["souls"] = self._souls_confidence(t)

        phase = "paused" if decision.status == "paused" else "in_game"
        return self._tick(obs, phase, decision, events, t, self.features(t), new_match)

    def _update_souls(self, obs: HudObservation, screen: str, faction: str, t: int) -> None:
        players = obs.player_souls.get(screen, [])
        for i, ps in enumerate(players):
            self.player_souls[screen][i].update(ps.value, t)
        ts = obs.team_souls.get(screen)
        if ts is None or ts.value is None:
            return
        # The total must agree with the six player boxes of the same frame when all were
        # read. Boxes are floored to 0.1k or 1k and the total to 1k, so the total lies in
        # (sum - 1k, sum + 6k). A total outside that is a misread however often it repeats.
        values = [ps.value for ps in players]
        checked = len(values) == 6 and all(v is not None for v in values)
        if checked and not (sum(values) - 1500 <= ts.value <= sum(values) + 6500):
            return
        if self.souls[faction].update(ts.value, t):
            self._souls_hist[faction][t] = float(ts.value)
            self._souls_checked[faction] = checked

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
        states = [d.state for d in self.dead[screen]]
        if any(s is None for s in states):
            return None
        return 6 - sum(bool(s) for s in states)

    def _souls_180(self, faction: str, t: int) -> float | None:
        """Souls gained over the last 180 s of game time, scaled to exactly 180 s."""
        hist = self._souls_hist[faction]
        if not hist or not self._souls_fresh(faction, t):
            return None
        now_t = max(hist)
        base_t = min(hist, key=lambda ht: abs(ht - (now_t - 180)))
        if abs(base_t - (now_t - 180)) > 15:
            return None
        return (hist[now_t] - hist[base_t]) * 180.0 / (now_t - base_t)

    def features(self, t: int) -> dict[str, float | None]:
        """Model input as of game time `t` (contract section 2). Unknown stays None."""
        m = self.match
        assert m is not None
        f: dict[str, float | None] = {"game_time_s": float(t)}
        window_ok = m.kills_complete or (
            self._window_gap_t is not None and t - self._window_gap_t >= KILL_WINDOW_S
        )
        for faction in FACTIONS:
            fresh = self._souls_fresh(faction, t)
            f[f"{faction}_souls"] = float(self.souls[faction].value) if fresh else None
            f[f"{faction}_kills"] = float(m.kills[faction]) if m.kills_complete else None
            recent = sum(
                1
                for e in m.events
                if e.type == "death"
                and e.status != "voided"
                and e.side == faction
                and e.game_time_s is not None
                and t - KILL_WINDOW_S < e.game_time_s <= t
            )
            f[f"{faction}_kills_180s"] = float(recent) if window_ok else None
            alive = self._alive(faction)
            f[f"{faction}_alive"] = float(alive) if alive is not None else None
            f[f"{faction}_souls_180s"] = self._souls_180(faction, t)
            lost = m.structures_lost[faction]
            obj = m.objectives_observed
            f[f"{faction}_guardians_lost"] = float(lost.get("guardian", 0)) if obj else None
            f[f"{faction}_walkers_lost"] = float(lost.get("walker", 0)) if obj else None
            f[f"{faction}_base_lost"] = (
                float(lost.get("base_guardian", 0) + lost.get("shrine", 0)) if obj else None
            )
            f[f"{faction}_mid_boss"] = None  # not read from the broadcast yet
        return f

    def _state(self, obs: HudObservation, phase: str, t: int | None) -> dict:
        """Contract section 4, without `win_probability`, `health` and `wall_time`, which the
        pipeline adds."""
        m = self.match
        sides: dict[str, Any] = {}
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
                "kills": m.kills[faction],
                "kills_complete": m.kills_complete,
                "alive": self._alive(faction),
                "structures_lost": dict(m.structures_lost[faction])
                if m.objectives_observed
                else None,
            }
        recent = []
        if m is not None:
            shown = [e for e in m.events if e.type in ("death", "objective")]
            for e in [e for e in shown if e.status != "voided"][-5:]:
                recent.append(
                    {
                        "event_id": e.event_id,
                        "type": "kill" if e.type == "death" else e.type,
                        "game_time_s": e.game_time_s,
                        "side": e.side,
                        "victim_side": e.affected_side,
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
