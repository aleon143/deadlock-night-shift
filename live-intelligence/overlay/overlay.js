/* Night Shift live overlay: renders `dlns-live/served/1` envelopes from the local service.
 *
 * Rule that everything here follows: a probability is drawn only while the service says `live`
 * AND this page has an open connection. Otherwise figures are removed and the reason is shown.
 */
(function () {
  'use strict';

  var params = new URLSearchParams(window.location.search);
  var $ = function (id) {
    return document.getElementById(id);
  };
  var el = {
    stage: $('stage'),
    card: $('card'),
    clock: $('clock'),
    nameL: $('name-l'),
    nameR: $('name-r'),
    pctL: $('pct-l'),
    pctR: $('pct-r'),
    msg: $('msg'),
    barL: $('bar-l'),
    barR: $('bar-r'),
    areaTop: $('area-top'),
    areaBottom: $('area-bottom'),
    line: $('line'),
    tip: $('tip'),
    events: $('events'),
    status: $('status'),
    conf: $('conf'),
    meta: $('meta'),
  };

  // ── options ────────────────────────────────────────────────────────
  var POSITIONS = ['mr', 'ml', 'tr', 'tl', 'br', 'bl', 'bc', 'tc', 'lower'];
  var THEMES = ['dark', 'light', 'contrast'];
  var pos = POSITIONS.indexOf(params.get('pos')) >= 0 ? params.get('pos') : 'mr';
  var theme = THEMES.indexOf(params.get('theme')) >= 0 ? params.get('theme') : 'dark';
  var scale = parseFloat(params.get('scale'));
  var flag = function (name) {
    var v = params.get(name);
    return v !== null && v !== '0' && v !== 'false';
  };
  var off = function (name) {
    var v = params.get(name);
    return v === '0' || v === 'false';
  };
  var autohide = flag('autohide');
  var demo = params.get('demo');
  if (demo === '0' || demo === 'false') demo = null;

  el.card.classList.add('pos-' + pos);
  document.body.classList.add('theme-' + theme);
  if (isFinite(scale) && scale >= 0.4 && scale <= 3) {
    el.card.style.setProperty('--scale', String(scale));
  }
  ['x', 'y'].forEach(function (axis) {
    var v = parseFloat(params.get(axis));
    if (isFinite(v) && v >= 0 && v <= 1000) el.card.style.setProperty('--m' + axis, v + 'px');
  });
  if (flag('compact')) el.card.classList.add('compact');
  if (off('events')) el.card.classList.add('no-events');
  if (off('experimental')) el.card.classList.add('no-tag');
  if (off('graph')) el.card.classList.add('no-graph');
  var bg = params.get('bg'); // layout checks only
  if (bg === 'bright' || bg === 'dark') el.stage.classList.add('bg-' + bg);

  // ── model ──────────────────────────────────────────────────────────
  var SIDES = ['amber', 'sapphire'];
  var SIDE_FALLBACK = { amber: 'Amber', sapphire: 'Sapphire' };
  var EVENT_LABELS = {
    kill: 'kill',
    revive: 'revived with the rejuvenator',
    guardian: 'took a guardian',
    walker: 'took a walker',
    base_guardian: 'took a base guardian',
    shrine: 'took a shrine',
    mid_boss: 'claimed mid boss',
    rejuvenator: 'claimed the rejuvenator',
    patron: 'broke the patron',
  };
  var MESSAGES = {
    connecting: 'Connecting',
    disconnected: 'Disconnected',
    stale: 'Signal lost',
    unreliable: 'Reading unreliable',
    idle: 'Waiting for match',
  };
  var PHASE_MESSAGES = {
    draft: 'Draft',
    desk: 'Waiting for match',
    post_game: 'Game over',
    finished: 'Recording ended',
    replay: 'Replay',
    paused: 'Paused',
    unknown: 'Waiting for match',
  };
  var STATUS_WORDS = {
    live: 'Live',
    connecting: 'Connecting',
    disconnected: 'Disconnected',
    stale: 'Signal lost',
    unreliable: 'Low confidence',
    idle: 'Idle',
  };
  var MAX_EVENTS = 5;
  var HISTORY_MAX = 3600;
  var GAP_S = 20; // a longer hole in the history is drawn as a break, not a straight line

  var connection = demo ? 'open' : 'connecting';
  var envelope = null; // latest envelope that carried a snapshot
  var serverStatus = 'idle'; // refreshed by heartbeats too
  var history = []; // [game_time_s, p_amber]
  var historyMatch = null;
  var shownLeft = null; // integer percent currently displayed for the left team
  var targetLeft = null;
  var seenEvents = {};
  // A live frame whose game clock was not read ("clock reading pending") carries no
  // probability. The last one is kept for at most HOLD_MS of wall time, for the same match,
  // so one missed reading does not grey the card out (live trial on week 57: 124 such frames
  // in a game, most of them single, during fights). Longer than that, the card says so.
  var HOLD_MS = 2000;
  var held = null; // {p: amber probability, clock: game time, match: match id, at: ms}

  function isNumber(v) {
    return typeof v === 'number' && isFinite(v);
  }

  function obj(v) {
    return v && typeof v === 'object' && !Array.isArray(v) ? v : {};
  }

  /** Which side is drawn on the left: taken from `sides.*.screen`, never from team identity. */
  function leftSide(snapshot) {
    var sides = obj(obj(snapshot).sides);
    var a = obj(sides.amber).screen;
    var s = obj(sides.sapphire).screen;
    if (a === 'right' || s === 'left') return 'sapphire';
    return 'amber';
  }

  function teamName(snapshot, side) {
    var name = obj(obj(obj(snapshot).sides)[side]).team_name;
    return typeof name === 'string' && name.trim() ? name.trim() : SIDE_FALLBACK[side];
  }

  function effectiveStatus() {
    if (connection !== 'open') return connection;
    return STATUS_WORDS[serverStatus] ? serverStatus : 'unreliable';
  }

  function amberProbability(snapshot) {
    var wp = obj(snapshot).win_probability;
    if (!wp) return null;
    if (isNumber(wp.amber)) return Math.min(1, Math.max(0, wp.amber));
    if (isNumber(wp.sapphire)) return Math.min(1, Math.max(0, 1 - wp.sapphire));
    return null;
  }

  // ── history ────────────────────────────────────────────────────────
  function pushHistory(snapshot) {
    var matchId = snapshot.match_id;
    if (matchId !== null && matchId !== undefined && matchId !== historyMatch) {
      history = [];
      historyMatch = matchId;
    }
    var p = amberProbability(snapshot);
    var t = snapshot.game_time_s;
    if (p === null || !isNumber(t)) return;
    while (history.length && history[history.length - 1][0] >= t) history.pop();
    history.push([t, p]);
    if (history.length > HISTORY_MAX) history.splice(0, history.length - HISTORY_MAX);
  }

  function loadHistory() {
    if (demo) return;
    window.DlnsLive.fetchJson(base, '/history')
      .then(function (data) {
        if (!data || !Array.isArray(data.points)) return;
        history = data.points.filter(function (pt) {
          return Array.isArray(pt) && isNumber(pt[0]) && isNumber(pt[1]);
        });
        historyMatch = data.match_id === undefined ? null : data.match_id;
        drawGraph();
      })
      .catch(function () {
        /* the graph simply starts from now */
      });
  }

  var W = 368;
  var H = 44;
  var MID = H / 2;

  function drawGraph() {
    var left = leftSide(envelope && envelope.snapshot);
    var right = left === 'amber' ? 'sapphire' : 'amber';
    el.areaTop.setAttribute('data-side', left);
    el.areaBottom.setAttribute('data-side', right);
    if (history.length < 2) {
      el.line.setAttribute('d', '');
      el.areaTop.setAttribute('d', '');
      el.areaBottom.setAttribute('d', '');
      el.tip.setAttribute('cx', '-10');
      return;
    }
    // Thin out long games: at most one point per horizontal pixel pair.
    var step = Math.max(1, Math.ceil(history.length / (W / 2)));
    var pts = [];
    for (var i = 0; i < history.length; i += step) pts.push(history[i]);
    if (pts[pts.length - 1] !== history[history.length - 1]) pts.push(history[history.length - 1]);

    var t0 = pts[0][0];
    var t1 = Math.max(pts[pts.length - 1][0], t0 + 120);
    var x = function (t) {
      return ((t - t0) / (t1 - t0)) * (W - 4) + 2;
    };
    var y = function (pAmber) {
      var pLeft = left === 'amber' ? pAmber : 1 - pAmber;
      return 2 + (1 - pLeft) * (H - 4);
    };
    var line = '';
    var area = '';
    var runStart = null;
    var prev = null;
    var closeRun = function () {
      if (runStart !== null && prev !== null) {
        area += 'L' + x(prev[0]).toFixed(1) + ',' + MID + 'Z';
      }
    };
    pts.forEach(function (pt) {
      var px = x(pt[0]).toFixed(1);
      var py = y(pt[1]).toFixed(1);
      if (prev === null || pt[0] - prev[0] > GAP_S * step) {
        closeRun();
        runStart = pt;
        line += 'M' + px + ',' + py;
        area += 'M' + px + ',' + MID + 'L' + px + ',' + py;
      } else {
        line += 'L' + px + ',' + py;
        area += 'L' + px + ',' + py;
      }
      prev = pt;
    });
    closeRun();
    el.line.setAttribute('d', line);
    el.areaTop.setAttribute('d', area);
    el.areaBottom.setAttribute('d', area);
    el.tip.setAttribute('cx', x(prev[0]).toFixed(1));
    el.tip.setAttribute('cy', y(prev[1]).toFixed(1));
  }

  // ── figures ────────────────────────────────────────────────────────
  var ticker = null;

  function paintFigures() {
    if (shownLeft === null) {
      el.pctL.textContent = '–';
      el.pctR.textContent = '–';
      return;
    }
    el.pctL.textContent = shownLeft + '%';
    el.pctR.textContent = 100 - shownLeft + '%';
  }

  function setTarget(pLeft) {
    if (pLeft === null) {
      targetLeft = shownLeft = null;
      clearInterval(ticker);
      ticker = null;
      paintFigures();
      return;
    }
    var exact = Math.min(99, Math.max(1, pLeft * 100));
    // Hysteresis: a value hovering around x.5 must not flip the digit on every update.
    if (targetLeft === null || Math.abs(exact - targetLeft) >= 0.8) {
      targetLeft = Math.round(exact);
    }
    if (shownLeft === null) {
      shownLeft = targetLeft;
      paintFigures();
      return;
    }
    if (ticker === null && shownLeft !== targetLeft) {
      ticker = setInterval(function () {
        if (shownLeft === null || shownLeft === targetLeft) {
          clearInterval(ticker);
          ticker = null;
          return;
        }
        var gap = targetLeft - shownLeft;
        shownLeft += Math.sign(gap) * Math.max(1, Math.round(Math.abs(gap) / 4));
        paintFigures();
      }, 50);
    }
  }

  // ── events ─────────────────────────────────────────────────────────
  function humanize(type) {
    return String(type || 'event').replace(/_/g, ' ');
  }

  function drawEvents(snapshot) {
    var raw = obj(snapshot).recent_events;
    var events = (Array.isArray(raw) ? raw : []).filter(function (e) {
      return e && typeof e === 'object';
    });
    // Newest first; the contract lists them oldest first, so reverse before a stable sort.
    events = events
      .slice()
      .reverse()
      .sort(function (a, b) {
        return (isNumber(b.game_time_s) ? b.game_time_s : -1) -
          (isNumber(a.game_time_s) ? a.game_time_s : -1);
      })
      .slice(0, MAX_EVENTS);
    var key = events
      .map(function (e, i) {
        return e.event_id || 'i' + i + ':' + e.type + ':' + e.game_time_s;
      })
      .join('|');
    if (el.events.getAttribute('data-key') === key) return;
    el.events.setAttribute('data-key', key);
    el.events.textContent = '';
    var nowSeen = {};
    events.forEach(function (e, i) {
      var id = e.event_id || 'i' + i + ':' + e.type + ':' + e.game_time_s;
      var side = SIDES.indexOf(e.side) >= 0 ? e.side : null;
      var li = document.createElement('li');
      li.className = 'event';
      if ((isNumber(e.confidence) && e.confidence < 0.6) || e.status === 'uncertain') {
        li.classList.add('event--unsure');
      }
      if (seenEvents[id]) li.style.animation = 'none';
      nowSeen[id] = true;

      var time = document.createElement('span');
      time.className = 'event__time';
      time.textContent = window.DlnsLive.formatClock(e.game_time_s) || '';
      var mark = document.createElement('span');
      mark.className = 'event__mark';
      var text = document.createElement('span');
      text.className = 'event__text';
      if (side) {
        mark.setAttribute('data-side', side);
        text.setAttribute('data-side', side);
        var who = document.createElement('b');
        who.textContent = teamName(snapshot, side);
        text.appendChild(who);
        text.appendChild(document.createTextNode(' ' + (EVENT_LABELS[e.type] || humanize(e.type))));
      } else {
        text.textContent = humanize(e.type);
      }
      li.appendChild(time);
      li.appendChild(mark);
      li.appendChild(text);
      el.events.appendChild(li);
    });
    seenEvents = nowSeen;
  }

  // ── render ─────────────────────────────────────────────────────────
  function render() {
    var status = effectiveStatus();
    var snapshot = envelope ? envelope.snapshot : null;
    var snap = obj(snapshot);
    var phase = snap.phase;
    var inGame = phase === 'in_game' || phase === null || phase === undefined;
    var pAmber = status === 'live' && inGame ? amberProbability(snapshot) : null;
    var heldClock = null;
    if (pAmber !== null) {
      held = { p: pAmber, clock: snap.game_time_s, match: snap.match_id, at: Date.now() };
    } else if (
      status === 'live' &&
      phase === 'in_game' &&
      held &&
      held.match === snap.match_id &&
      obj(snap.health).reason === 'clock reading pending' &&
      Date.now() - held.at <= HOLD_MS
    ) {
      pAmber = held.p;
      heldClock = held.clock;
    } else {
      held = null;
    }
    var showing = pAmber !== null;

    var left = leftSide(snapshot);
    var right = left === 'amber' ? 'sapphire' : 'amber';
    [el.nameL, el.pctL, el.barL].forEach(function (node) {
      node.setAttribute('data-side', left);
    });
    [el.nameR, el.pctR, el.barR].forEach(function (node) {
      node.setAttribute('data-side', right);
    });
    el.nameL.textContent = teamName(snapshot, left);
    el.nameR.textContent = teamName(snapshot, right);

    el.card.setAttribute('data-status', status);
    el.card.classList.toggle('is-off', !showing);
    el.card.classList.toggle('is-hidden', autohide && status === 'idle');

    var message = '';
    if (!showing) {
      if (status === 'live') message = inGame ? 'Calculating' : PHASE_MESSAGES[phase] || 'Stand by';
      else if (status === 'idle') message = PHASE_MESSAGES[phase] || MESSAGES.idle;
      else message = MESSAGES[status] || MESSAGES.unreliable;
    }
    el.msg.textContent = message;

    if (showing) {
      var pLeft = left === 'amber' ? pAmber : 1 - pAmber;
      setTarget(pLeft);
      el.barL.style.flexBasis = Math.min(99, Math.max(1, pLeft * 100)).toFixed(1) + '%';
    } else {
      setTarget(null);
      el.barL.style.flexBasis = '50%';
    }

    // The clock is only trusted while the signal is live (it may be held during a replay).
    var clockT = heldClock !== null ? heldClock : snap.game_time_s;
    var clock = status === 'live' ? window.DlnsLive.formatClock(clockT) : null;
    el.clock.textContent = clock || '–:––';

    el.status.textContent = STATUS_WORDS[status] || status;
    var level = 0;
    if (status === 'live') {
      var values = Object.keys(obj(snap.confidence))
        .map(function (k) {
          return snap.confidence[k];
        })
        .filter(isNumber);
      if (values.length) {
        var worst = Math.min.apply(null, values);
        level = worst >= 0.9 ? 3 : worst >= 0.7 ? 2 : 1;
      }
    }
    el.conf.setAttribute('data-level', String(level));
    var tier = obj(snap.win_probability).tier;
    // A variant is named only when the kill count is incomplete (after a gap or a late
    // start): the probability then comes from souls, players alive and structures.
    var label = 'Model tier ' + tier;
    if (obj(snap.win_probability).variant) label += ' + structures, no kill count';
    el.meta.textContent = showing && isNumber(tier) ? label : demo ? 'Demo data' : '';

    drawEvents(snapshot);
    drawGraph();
  }

  function onState(data) {
    if (!data || typeof data !== 'object') return;
    envelope = data;
    serverStatus = data.status;
    if (data.status === 'live' && data.snapshot) pushHistory(data.snapshot);
    else if (data.snapshot) {
      var id = data.snapshot.match_id;
      if (id !== null && id !== undefined && id !== historyMatch) {
        history = [];
        historyMatch = id;
      }
    }
    render();
  }

  function onHeartbeat(data) {
    if (!data || typeof data !== 'object') return;
    if (data.status !== serverStatus) {
      serverStatus = data.status;
      render();
    }
  }

  // ── demo mode: built-in synthetic data, no server ──────────────────
  function startDemo(mode) {
    var seed = 59;
    var rand = function () {
      seed = (seed + 0x6d2b79f5) | 0;
      var t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
    var swap = flag('swap'); // put amber on the right, to check that sides follow `screen`
    var gameTime = 540;
    var logit = -0.5;
    var kills = { amber: 5, sapphire: 8 };
    var events = [];
    var n = 0;
    var tick = 0;

    function advance() {
      gameTime += 4;
      logit = 0.97 * logit + (rand() - 0.47) * 0.5;
      if (rand() < 0.22) {
        var killer = rand() < 1 / (1 + Math.exp(-logit)) ? 'amber' : 'sapphire';
        kills[killer] += 1;
        logit += killer === 'amber' ? 0.18 : -0.18;
        n += 1;
        var kind = n % 7 === 0 ? 'walker' : n % 5 === 0 ? 'guardian' : 'kill';
        events.push({
          event_id: 'demo-' + n,
          type: kind,
          game_time_s: gameTime,
          side: killer,
          victim_side: killer === 'amber' ? 'sapphire' : 'amber',
          confidence: 0.55 + rand() * 0.44,
        });
        if (events.length > MAX_EVENTS) events.shift();
      }
    }

    function build(status, phase) {
      var p = 1 / (1 + Math.exp(-logit));
      var live = status === 'live' && phase === 'in_game';
      return {
        schema: 'dlns-live/served/1',
        seq: tick,
        status: status,
        reason: null,
        age_s: 0.2,
        snapshot: {
          schema: 'dlns-live/state/1',
          source_id: 'synthetic:overlay-demo',
          phase: phase,
          match_id: 999000002,
          game_time_s: gameTime,
          sides: {
            amber: {
              team_name: 'DEMO LANTERNS',
              screen: swap ? 'right' : 'left',
              souls: 38000,
              kills: kills.amber,
              alive: 6,
            },
            sapphire: {
              team_name: 'DEMO HARBOR',
              screen: swap ? 'left' : 'right',
              souls: 41000,
              kills: kills.sapphire,
              alive: 5,
            },
          },
          win_probability: live
            ? { amber: p, sapphire: 1 - p, tier: 2, model_version: 'synthetic-demo' }
            : null,
          confidence: { clock: 0.99, souls: status === 'unreliable' ? 0.3 : 0.95, match_id: 1 },
          health: { status: status, stale_s: 0.3, fps: 4, reason: null },
          recent_events: events.slice(),
        },
      };
    }

    // Warm the graph up so a still screenshot shows a full card.
    for (var i = 0; i < 90; i += 1) {
      advance();
      onState(build('live', 'in_game'));
    }

    var fixed = { live: 1, stale: 1, idle: 1, unreliable: 1, disconnected: 1, replay: 1 };
    if (fixed[mode]) {
      if (mode === 'disconnected') connection = 'disconnected';
      else if (mode === 'replay') onState(build('live', 'replay'));
      else if (mode === 'idle') onState(build('idle', 'desk'));
      else onState(build(mode, 'in_game'));
      if (mode !== 'live') {
        render();
        return;
      }
    }
    // Cycle: mostly live, with each failure state shown for a few seconds.
    setInterval(function () {
      tick += 1;
      var beat = fixed[mode] ? 0 : tick % 120;
      if (beat >= 60 && beat < 68) return onState(build('stale', 'in_game'));
      if (beat >= 84 && beat < 90) return onState(build('unreliable', 'in_game'));
      if (beat >= 104 && beat < 110) return onState(build('live', 'replay'));
      if (beat >= 110) return onState(build('idle', 'desk'));
      advance();
      onState(build('live', 'in_game'));
    }, 500);
  }

  // ── start ──────────────────────────────────────────────────────────
  var base = params.get('server') || '';
  render();
  if (demo) {
    startDemo(demo);
  } else {
    window.DlnsLive.connect({
      base: base,
      onState: onState,
      onHeartbeat: onHeartbeat,
      onConnection: function (state) {
        if (state === connection) return;
        var reopened = state === 'open' && connection !== 'open';
        // 'connecting' after a drop still reads as disconnected: nothing is arriving.
        if (state === 'connecting' && connection === 'disconnected') return;
        connection = state;
        if (reopened) loadHistory();
        render();
      },
    });
  }
})();
