/* ReplaySource: stands in for the Tracker page's EventSource('/tracker/events').
 *
 * It plays a recorded clip (tools/make_clip.py) as retina-tracker's stream
 * would: a `snapshot` of the view window on connect and at every loop, then a
 * `delta` each second with what the recording added since. Messages use the
 * stream's own shape, so the page draws them unchanged.
 *
 * The playback clock is shared by every source, so changing the View window
 * reconnects without restarting the clip. It stops while the page is hidden
 * or scrolled out of view. See README.md.
 */
(function () {
    'use strict';

    var CLASSES = ['associated', 'unassociated', 'below_snr'];
    var TICK_MS = 1000;      // the sidecar sends about one message a second

    var clip = null;         // the loaded clip, timestamps as offsets from clip.base
    var speed = 1;
    var cursor = 0;          // clip time played up to, in ms from clip.base
    var lastWall = 0;        // browser time cursor last advanced
    var visible = true;

    // First index at or after `t` in a sorted array.
    function bisect(ts, t) {
        var lo = 0, hi = ts.length;
        while (lo < hi) {
            var mid = (lo + hi) >> 1;
            if (ts[mid] < t) lo = mid + 1; else hi = mid;
        }
        return lo;
    }

    // Columns with lo <= t < hi, timestamps made absolute again.
    function slice(cols, lo, hi) {
        var a = bisect(cols.t, lo), b = bisect(cols.t, hi);
        return {
            t: cols.t.slice(a, b).map(function (t) { return t + clip.base; }),
            delay: cols.delay.slice(a, b),
            doppler: cols.doppler.slice(a, b),
            snr: cols.snr.slice(a, b)
        };
    }

    function message(lo, hi) {
        var msg = { detections: {}, tracks: {} };
        CLASSES.forEach(function (c) { msg.detections[c] = slice(clip.detections[c], lo, hi); });
        Object.keys(clip.tracks).forEach(function (id) {
            var trk = clip.tracks[id];
            var cols = slice(trk, lo, hi);
            if (!cols.t.length) return;
            cols.meta = trk.meta;
            msg.tracks[id] = cols;
        });
        return msg;
    }

    // Moves the shared clock on by the browser time since it last moved,
    // unless the replay is out of sight. Returns true when it wrapped.
    function advance() {
        var now = Date.now();
        var elapsed = visible ? now - lastWall : 0;
        lastWall = now;
        cursor += elapsed * speed;
        if (cursor < clip.play_to) return false;
        cursor = clip.play_from;
        return true;
    }

    function ReplaySource(windowS) {
        this._listeners = {};
        this._windowMs = windowS * 1000;
        this._closed = false;
        this._timer = null;
        this.onerror = null;
        var self = this;
        // Async, like a real connection, so the page can add its listeners.
        setTimeout(function () { self._open(); }, 0);
    }

    ReplaySource.prototype.addEventListener = function (name, fn) {
        (this._listeners[name] || (this._listeners[name] = [])).push(fn);
    };

    ReplaySource.prototype.close = function () {
        this._closed = true;
        clearInterval(this._timer);
    };

    ReplaySource.prototype._emit = function (name, msg) {
        if (this._closed) return;
        var ev = { type: name, data: JSON.stringify(msg) };
        (this._listeners[name] || []).forEach(function (fn) { fn(ev); });
    };

    ReplaySource.prototype._snapshot = function () {
        this._emit('snapshot', message(cursor - this._windowMs, cursor));
    };

    ReplaySource.prototype._open = function () {
        var self = this;
        advance();
        this._snapshot();
        this._timer = setInterval(function () {
            var from = cursor;
            if (advance()) self._snapshot();
            else if (cursor > from) self._emit('delta', message(from, cursor));
        }, TICK_MS);
    };

    // Loads the clip, then calls ready(). Playback starts at the clip's
    // play_from, with the preroll before it already in the window.
    function load(url, opts, ready) {
        speed = opts.speed || 1;
        fetch(url)
            .then(function (r) {
                if (!r.ok) throw new Error('HTTP ' + r.status);
                return r.json();
            })
            .then(function (data) {
                clip = data;
                cursor = clip.play_from;
                lastWall = Date.now();
                ready(null);
            })
            .catch(function (e) { ready(e); });
    }

    // Out of sight is the tab being hidden or, inside the landing page's
    // iframe, the frame being scrolled away.
    function setVisible(v) {
        if (clip) advance();     // bank the time played before the change
        visible = v;
    }
    document.addEventListener('visibilitychange', function () {
        setVisible(document.visibilityState === 'visible');
    });
    if ('IntersectionObserver' in window) {
        new IntersectionObserver(function (entries) {
            setVisible(entries[0].isIntersecting && document.visibilityState === 'visible');
        }).observe(document.documentElement);
    }

    window.TrackerReplay = {
        load: load,
        Source: ReplaySource,
        info: function () {
            return clip && {
                speed: speed,
                startAt: clip.base + clip.play_from,
                elapsed: cursor - clip.play_from,
                length: clip.play_to - clip.play_from
            };
        }
    };
})();
