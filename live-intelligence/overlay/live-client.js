/* Shared by the overlay and the debug view: SSE connection with reconnect and a silence watchdog.
 *
 * DlnsLive.connect({ base, onState, onHeartbeat, onConnection }) -> { close() }
 *   onState(envelope)      a `dlns-live/served/1` envelope with a snapshot
 *   onHeartbeat(envelope)  the same without `snapshot` (status/age only), about once a second
 *   onConnection(state)    'connecting' | 'open' | 'disconnected'
 *
 * The server sends a heartbeat every second, so `silenceMs` without any message means the
 * connection is dead even if the socket has not noticed; the stream is then reopened.
 */
(function () {
  'use strict';

  function connect(options) {
    var base = (options.base || '').replace(/\/+$/, '');
    var silenceMs = options.silenceMs || 4000;
    var source = null;
    var retryTimer = null;
    var watchdog = null;
    var attempt = 0;
    var closed = false;
    var lastMessage = 0;

    function notify(state) {
      if (options.onConnection) options.onConnection(state);
    }

    function parse(event) {
      try {
        return JSON.parse(event.data);
      } catch (err) {
        return null;
      }
    }

    function scheduleRetry() {
      if (closed || retryTimer) return;
      var delay = Math.min(5000, 500 * Math.pow(2, attempt));
      attempt += 1;
      retryTimer = setTimeout(function () {
        retryTimer = null;
        open();
      }, delay);
    }

    function drop() {
      if (source) {
        source.onopen = source.onerror = null;
        source.close();
        source = null;
      }
      notify('disconnected');
      scheduleRetry();
    }

    function open() {
      if (closed) return;
      notify('connecting');
      try {
        source = new EventSource(base + '/events');
      } catch (err) {
        drop();
        return;
      }
      lastMessage = Date.now();
      source.onopen = function () {
        lastMessage = Date.now();
      };
      source.addEventListener('state', function (event) {
        var data = parse(event);
        if (!data) return;
        lastMessage = Date.now();
        attempt = 0;
        notify('open');
        if (options.onState) options.onState(data);
      });
      source.addEventListener('heartbeat', function (event) {
        var data = parse(event);
        if (!data) return;
        lastMessage = Date.now();
        attempt = 0;
        notify('open');
        if (options.onHeartbeat) options.onHeartbeat(data);
      });
      // Reconnect ourselves instead of relying on EventSource's own retry, which gives up
      // for good on some failures (for example an HTTP error while the service restarts).
      source.onerror = drop;
    }

    watchdog = setInterval(function () {
      if (source && Date.now() - lastMessage > silenceMs) drop();
    }, 500);

    open();

    return {
      close: function () {
        closed = true;
        clearInterval(watchdog);
        clearTimeout(retryTimer);
        if (source) source.close();
      },
    };
  }

  function fetchJson(base, path) {
    return fetch((base || '').replace(/\/+$/, '') + path, { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error(path + ' -> HTTP ' + r.status);
      return r.json();
    });
  }

  function formatClock(seconds) {
    if (typeof seconds !== 'number' || !isFinite(seconds) || seconds < 0) return null;
    var s = Math.floor(seconds);
    var m = Math.floor(s / 60);
    var rest = s % 60;
    return m + ':' + (rest < 10 ? '0' : '') + rest;
  }

  window.DlnsLive = { connect: connect, fetchJson: fetchJson, formatClock: formatClock };
})();
