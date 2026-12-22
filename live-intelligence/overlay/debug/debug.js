/* Developer view: everything the service knows, unfiltered. */
(function () {
  'use strict';

  var $ = function (id) {
    return document.getElementById(id);
  };
  var fmtClock = window.DlnsLive.formatClock;
  var eventLog = []; // newest first
  var eventIds = {};
  var EVENT_LOG_MAX = 200;
  var lastMatch;

  function isNumber(v) {
    return typeof v === 'number' && isFinite(v);
  }
  function obj(v) {
    return v && typeof v === 'object' && !Array.isArray(v) ? v : {};
  }
  function show(v) {
    return v === null || v === undefined || v === '' ? '—' : String(v);
  }
  function pct(v) {
    return isNumber(v) ? (v * 100).toFixed(1) + '%' : '—';
  }

  function row(cells) {
    var tr = document.createElement('tr');
    cells.forEach(function (cell) {
      var td = document.createElement('td');
      if (cell && typeof cell === 'object') {
        td.textContent = show(cell.text);
        if (cell.cls) td.className = cell.cls;
      } else {
        td.textContent = show(cell);
      }
      tr.appendChild(td);
    });
    return tr;
  }

  function emptyRow(span, text) {
    var tr = document.createElement('tr');
    var td = document.createElement('td');
    td.colSpan = span;
    td.className = 'muted';
    td.textContent = text;
    tr.appendChild(td);
    return tr;
  }

  function fill(body, rows, span, emptyText) {
    body.textContent = '';
    if (!rows.length) body.appendChild(emptyRow(span, emptyText));
    rows.forEach(function (r) {
      body.appendChild(r);
    });
  }

  function setStatus(env) {
    var status = $('status');
    status.textContent = show(env.status);
    status.setAttribute('data-state', env.status || 'idle');
    var age = isNumber(env.age_s) ? ' · last snapshot ' + env.age_s.toFixed(1) + ' s ago' : '';
    $('reason').textContent = (env.reason || '') + age;
  }

  function renderFacts(env) {
    var snap = obj(env.snapshot);
    var wp = obj(snap.win_probability);
    var health = obj(snap.health);
    var facts = [
      ['Service status', env.status],
      ['Reason', env.reason],
      ['Sequence', env.seq],
      ['Snapshot age', isNumber(env.age_s) ? env.age_s.toFixed(2) + ' s' : null],
      ['Stale after', isNumber(env.stale_after_s) ? env.stale_after_s + ' s' : null],
      ['Phase', snap.phase],
      ['Match id', snap.match_id],
      ['Game clock', fmtClock(snap.game_time_s)],
      ['Source', snap.source_id],
      ['Video time', isNumber(snap.video_time_s) ? snap.video_time_s.toFixed(1) + ' s' : null],
      ['Wall time', snap.wall_time],
      ['Engine health', health.status],
      ['Engine stale', isNumber(health.stale_s) ? health.stale_s + ' s' : null],
      ['Engine fps', health.fps],
      ['Engine reason', health.reason],
      ['Model tier', wp.tier],
      ['Model variant (kill count incomplete)', wp.variant],
      ['Model version', wp.model_version],
    ];
    var dl = $('facts');
    dl.textContent = '';
    facts.forEach(function (pair) {
      var dt = document.createElement('dt');
      dt.textContent = pair[0];
      var dd = document.createElement('dd');
      dd.textContent = show(pair[1]);
      dl.appendChild(dt);
      dl.appendChild(dd);
    });
  }

  function renderConfidence(snap) {
    var conf = obj(snap.confidence);
    var rows = Object.keys(conf)
      .sort()
      .map(function (key) {
        var v = conf[key];
        var level = !isNumber(v) ? 'not observed' : v >= 0.9 ? 'high' : v >= 0.7 ? 'medium' : 'low';
        return row([
          key,
          { text: isNumber(v) ? v.toFixed(2) : null, cls: 'num' },
          { text: level, cls: isNumber(v) ? 'level-' + level : 'muted' },
        ]);
      });
    fill($('conf-body'), rows, 3, 'No confidence values in the snapshot.');
  }

  function renderSides(snap) {
    var sides = obj(snap.sides);
    var wp = obj(snap.win_probability);
    var rows = ['amber', 'sapphire'].map(function (side) {
      var s = obj(sides[side]);
      return row([
        { text: side, cls: 'side-' + side },
        s.team_name,
        s.screen,
        { text: isNumber(s.souls) ? s.souls.toLocaleString('en-US') : null, cls: 'num' },
        { text: s.kills, cls: 'num' },
        { text: s.alive, cls: 'num' },
        { text: pct(wp[side]), cls: 'num' },
      ]);
    });
    fill($('sides-body'), rows, 7, 'No snapshot yet.');
  }

  function renderEvents(snap) {
    if (snap.match_id !== undefined && snap.match_id !== null && snap.match_id !== lastMatch) {
      lastMatch = snap.match_id;
      eventLog = [];
      eventIds = {};
    }
    var added = false;
    (Array.isArray(snap.recent_events) ? snap.recent_events : []).forEach(function (e) {
      if (!e || typeof e !== 'object') return;
      var id = e.event_id || [e.type, e.game_time_s, e.side].join(':');
      if (eventIds[id]) return;
      eventIds[id] = true;
      eventLog.unshift(e);
      added = true;
    });
    if (!added && eventLog.length) return;
    if (eventLog.length > EVENT_LOG_MAX) eventLog.length = EVENT_LOG_MAX;
    var rows = eventLog.map(function (e) {
      return row([
        { text: fmtClock(e.game_time_s), cls: 'num' },
        e.type,
        { text: e.side, cls: e.side ? 'side-' + e.side : '' },
        { text: e.victim_side, cls: e.victim_side ? 'side-' + e.victim_side : '' },
        { text: isNumber(e.confidence) ? e.confidence.toFixed(2) : null, cls: 'num' },
        e.event_id,
      ]);
    });
    fill($('events-body'), rows, 6, 'No events seen since this page was opened.');
    $('events-count').textContent = eventLog.length ? '(' + eventLog.length + ')' : '';
  }

  // ── chart ──────────────────────────────────────────────────────────
  var NS = 'http://www.w3.org/2000/svg';
  var CW = 640;
  var CH = 200;
  var PAD = { l: 40, r: 10, t: 10, b: 24 };

  function svg(name, attrs, text) {
    var node = document.createElementNS(NS, name);
    Object.keys(attrs).forEach(function (k) {
      node.setAttribute(k, attrs[k]);
    });
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function renderChart(points) {
    var grid = $('chart-grid');
    grid.textContent = '';
    var plotW = CW - PAD.l - PAD.r;
    var plotH = CH - PAD.t - PAD.b;
    var y = function (p) {
      return PAD.t + (1 - p) * plotH;
    };
    [0, 0.25, 0.5, 0.75, 1].forEach(function (p) {
      grid.appendChild(
        svg('line', {
          x1: PAD.l,
          x2: CW - PAD.r,
          y1: y(p),
          y2: y(p),
          class: p === 0.5 ? 'grid-line mid-line' : 'grid-line',
        })
      );
      grid.appendChild(
        svg('text', { x: PAD.l - 6, y: y(p) + 4, 'text-anchor': 'end' }, p * 100 + '%')
      );
    });
    if (points.length < 2) {
      $('chart-line').setAttribute('d', '');
      $('chart-note').textContent = points.length ? '1 point.' : 'No points yet.';
      return;
    }
    var t0 = points[0][0];
    var t1 = Math.max(points[points.length - 1][0], t0 + 60);
    var x = function (t) {
      return PAD.l + ((t - t0) / (t1 - t0)) * plotW;
    };
    [t0, (t0 + t1) / 2, t1].forEach(function (t, i) {
      grid.appendChild(
        svg(
          'text',
          { x: x(t), y: CH - 6, 'text-anchor': i === 0 ? 'start' : i === 1 ? 'middle' : 'end' },
          fmtClock(t)
        )
      );
    });
    var d = '';
    var prev = null;
    points.forEach(function (pt) {
      var gap = prev !== null && pt[0] - prev[0] > 20;
      d += (prev === null || gap ? 'M' : 'L') + x(pt[0]).toFixed(1) + ',' + y(pt[1]).toFixed(1);
      prev = pt;
    });
    $('chart-line').setAttribute('d', d);
    var last = points[points.length - 1];
    $('chart-note').textContent =
      points.length +
      ' points, ' +
      fmtClock(t0) +
      ' to ' +
      fmtClock(last[0]) +
      ' game time; latest amber ' +
      pct(last[1]) +
      '. Breaks mark periods without a live probability.';
  }

  function refreshHistory() {
    window.DlnsLive.fetchJson('', '/history')
      .then(function (data) {
        renderChart(Array.isArray(data.points) ? data.points : []);
      })
      .catch(function () {});
  }

  // ── frame ──────────────────────────────────────────────────────────
  var frameUrl = null;
  function refreshFrame() {
    if ($('frame-pause').checked || document.hidden) return;
    fetch('/debug/frame.jpg', { cache: 'no-store' })
      .then(function (r) {
        if (!r.ok) throw new Error('no frame');
        return r.blob();
      })
      .then(function (blob) {
        var next = URL.createObjectURL(blob);
        var img = $('frame');
        img.src = next;
        img.hidden = false;
        $('frame-none').hidden = true;
        if (frameUrl) URL.revokeObjectURL(frameUrl);
        frameUrl = next;
      })
      .catch(function () {
        $('frame').hidden = true;
        $('frame-none').hidden = false;
      });
  }

  // ── wiring ─────────────────────────────────────────────────────────
  function onState(env) {
    setStatus(env);
    var snap = obj(env.snapshot);
    renderFacts(env);
    renderConfidence(snap);
    renderSides(snap);
    renderEvents(snap);
    $('json').textContent = JSON.stringify(env, null, 2);
  }

  renderChart([]);
  window.DlnsLive.connect({
    base: '',
    onState: onState,
    onHeartbeat: setStatus,
    onConnection: function (state) {
      var conn = $('conn');
      conn.textContent = state === 'open' ? 'connected' : state;
      conn.setAttribute('data-state', state);
    },
  });
  setInterval(refreshHistory, 2000);
  refreshHistory();
  setInterval(refreshFrame, 500);
  refreshFrame();
})();
