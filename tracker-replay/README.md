# Tracker replay

The RETINA section of the landing page shows fifteen recorded minutes from a real node, played in a
copy of retina-gui's Tracker page. It replaced an iframe of radar3's live delay-Doppler display,
which was empty whenever that node was down or the sky was quiet, and only showed raw detections,
not tracks.

## Files

| File | What it is |
| --- | --- |
| `index.html` | retina-gui `templates/tracker.html` at commit `3881d63`, with `base.html` folded in. Every change from that copy is marked `REPLAY:`. |
| `common.css`, `scope-controls.js`, `units.js` | retina-gui `static/` at the same commit, unchanged. |
| `replay.js` | `TrackerReplay.Source`, which stands in for the page's `EventSource('/tracker/events')`. |
| `clip.json` | The recording, cut by `tools/make_clip.py`. |

The landing page loads it as `tracker-replay/?speed=2`.

## How the replay works

The Tracker page takes everything it draws from retina-tracker's SSE stream: a `snapshot` event that
replaces what it holds, then `delta` events that append. retina-tracker's history snapshot
(`history-snapshot.json.gz` in a calibration pull) is the same shape as that `snapshot` event, so
the page draws a recording with no change to its rendering.

`replay.js` plays the clip the way the sidecar would serve it:

- On connect, a `snapshot` of the View window up to the playback cursor.
- Every second, a `delta` with what the recording added since the last one. At 2x that is two
  seconds of recording.
- At the end, the cursor goes back to the start and a fresh `snapshot` follows, so the clip loops.

The page measures ages from the newest point it holds, not the browser clock, so "live" and
"4m ago" in the track rail read correctly for a recording. Clock times are shown as minutes into
the recording instead (see [Anonymity](#anonymity)).

The playback cursor is shared, so changing the View window reconnects without restarting the clip,
as reconnecting does against a node. The cursor stops while the tab is hidden or the frame is
scrolled out of view, so the replay picks up where the reader left it.

## What the copy leaves out

- **Wedge view.** It draws the receiver's coverage on a map, which places the node, and it reads the
  node's coverage endpoints. The clip drops track `lat`/`lon` for the same reason.
- **Stored Detections, Drone view, Clear buffer, Reset wedge.** They read or change a node.
- **The 4h View button.** The clip is 30 minutes. The 1h button stays and never fills; its footer
  says so, from "15m of 60m held" at the start of the loop to "30m of 60m held" at the end, which
  is the page's own note for short history.

The wedge and Stored Detections modules are replaced by stand-ins that do nothing, so the
rail and `setDisplay()` code that calls them is kept as it is in retina-gui.

## Anonymity

The repo and the site are public, so the clip, this README and the page say nothing that names the
node or would help place it. `tools/make_clip.py` does this every time it cuts a clip:

| Removed | Why it matters |
| --- | --- |
| The node's name | Node names identify their hosts. |
| Track `lat`/`lon` | They are ADS-B aircraft positions, which outline where the receiver can see. |
| ADS-B hex codes, replaced by `"matched"` | A hex plus a time can be looked up in public flight history, and the aircraft's path then places the receiver. The page only needs to know a track was matched, for its chip and filter. |
| The real date and time | Timestamps are moved so every clip starts at 2026-01-01 00:00 UTC, which the page never shows. The status line and the rail count minutes into the recording instead. |
| The date in track ids | retina-tracker's ids start with the date (`260101-00012C`); the clip keeps only the counter. |

Do not add the node's name, its exact frequency or the recording date to the caption, the page or
the commit history. The caption says only "the VHF band". The pull a clip came from belongs in the
pull's own folder in retina-tracker's local data, not here.

## The current clip

Fifteen minutes from one VHF node, with the 15 minutes before them held on open so the 15 min
window starts full. 49 tracks (9 ADS-B matched) and 22k detections, 0.6 MB (about 170 KB gzipped,
as GitHub Pages serves it). At 2x the loop takes seven and a half minutes.

The fifteen minutes are 41:00 to 56:00 of the busiest hour in the node's 4 h record (by tracks of
60+ points, then ADS-B matches). The clip used to be that whole hour. For about half of it the
node built no tracks, in spells of a minute or more and one over five, and the plot then looks
frozen: raw detections keep arriving, but they are pale and few against the thousands already
drawn. In this stretch the longest spell without a new track point is 71 s of recording, about
35 s on screen.

Track `meta` (ADS-B match, length, flags) is the tracker's final word at the end of the 4 h record,
so a track's ADS-B chip shows from its first point rather than from when the match was made.

To cut a new clip:

```
python3 tools/make_clip.py PATH/TO/history-snapshot.json.gz tracker-replay/clip.json \
    --minutes 15 --preroll 15
```

Without `--start` that plays the busiest 15 minutes by the same measure, which need not be the
stretch above. `--start YYYY-MM-DDTHH:MM` (UTC) says where the played part begins. For the current
clip that is the busiest hour's start plus 41 minutes; `--minutes 60` without `--start` prints
that hour's start. The real start is printed to the terminal and never written to the clip. If
the node's `process.ambiguity` or `capture.fs` differ from the current clip's node (delay -10 to
400 bins, fs 2 MHz, Doppler ±1000 Hz), update `AXES` in `index.html`, which is what retina-gui's
`axis_bounds()` would compute from them.

## Keeping it in step with retina-gui

This is a fork. Changes to the Tracker page in retina-gui do not reach it. To take them, copy
`templates/tracker.html` and the three `static/` files again, and reapply the `REPLAY:` changes,
which are listed by `grep -n REPLAY: index.html`.
