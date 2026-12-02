#!/usr/bin/env python3
"""Cut an anonymised replay clip for tracker-replay/ from a retina-tracker history snapshot.

The snapshot is the tracker's own record (the same shape as its SSE `snapshot`
event). The clip keeps that shape, trimmed to one window, with timestamps
stored as offsets from `base` and values rounded to what the stream carries.

The clip is published, so nothing in it may identify or locate the node.
See tracker-replay/README.md#anonymity.

    python3 tools/make_clip.py SNAPSHOT.json.gz tracker-replay/clip.json \
        --minutes 60 --preroll 15
"""

import argparse
import datetime as dt
import gzip
import json
import sys

CLASSES = ("associated", "unassociated", "below_snr")
META_KEYS = ("length", "max_velocity_ms", "is_anomalous", "anomaly_types", "shadow_fraction")

# Every clip starts here, whenever it was recorded: the real date and time,
# with public flight history, would help place the node.
NEUTRAL_BASE_MS = int(dt.datetime(2026, 1, 1, tzinfo=dt.UTC).timestamp() * 1000)

# Stands in for every ADS-B hex. A hex plus a time can be looked up in public
# flight history, and the aircraft's path then places the receiver.
ADSB_MATCHED = "matched"


def anon_id(track_id):
    """'260101-00012C' -> '00012C'. retina-tracker's ids start with the date."""
    return track_id.rsplit("-", 1)[-1] if track_id else track_id


def load(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt") as f:
        raw = f.read()
    try:
        return json.loads(raw)
    except ValueError:
        # Some pulls saved the SSE frame rather than its payload.
        for line in raw.splitlines():
            if line.startswith("data: "):
                return json.loads(line[6:])
        raise


def busiest_start(snap, minutes, preroll, step_min=5):
    """Start of the window with the most tracks of 60+ points, then the most
    ADS-B-matched tracks, then the most track points."""
    times = [t for c in snap["detections"].values() for t in c.get("t", [])]
    first, last = min(times), max(times)
    span, pre, step = minutes * 60_000, preroll * 60_000, step_min * 60_000
    best, start = None, first + pre
    while start + span <= last:
        end = start + span
        long_tracks = adsb = points = 0
        for trk in snap["tracks"].values():
            n = sum(1 for t in trk["t"] if start <= t < end)
            points += n
            long_tracks += n >= 60
            adsb += bool(n and (trk.get("meta") or {}).get("adsb_hex"))
        score = (long_tracks, adsb, points)
        if best is None or score > best[0]:
            best = (score, start)
        start += step
    if best is None:
        sys.exit("snapshot is shorter than preroll + minutes")
    return best[1]


def cut(cols, lo, hi):
    """The columns with lo <= t < hi, timestamps as offsets from lo.

    lat/lon are dropped: they are ADS-B aircraft positions, which place the
    receiver, and the replay has no map."""
    keep = [i for i, t in enumerate(cols["t"]) if lo <= t < hi]
    return {
        "t": [cols["t"][i] - lo for i in keep],
        "delay": [round(cols["delay"][i], 2) for i in keep],
        "doppler": [round(cols["doppler"][i], 2) for i in keep],
        "snr": [round(cols["snr"][i], 1) for i in keep],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("snapshot")
    ap.add_argument("out")
    ap.add_argument("--minutes", type=int, default=60, help="length that plays")
    ap.add_argument("--preroll", type=int, default=15,
                    help="minutes before the start held on open, so the window starts full")
    ap.add_argument("--start", help="UTC start of the played part, as YYYY-MM-DDTHH:MM; "
                                    "default: the busiest window")
    args = ap.parse_args()

    snap = load(args.snapshot)
    if args.start:
        start = int(dt.datetime.fromisoformat(args.start).replace(tzinfo=dt.UTC).timestamp() * 1000)
    else:
        start = busiest_start(snap, args.minutes, args.preroll)
    base = start - args.preroll * 60_000
    end = start + args.minutes * 60_000

    detections = {c: cut(snap["detections"].get(c) or {"t": [], "delay": [], "doppler": [], "snr": []},
                         base, end) for c in CLASSES}
    tracks = {}
    for tid, trk in snap["tracks"].items():
        cols = cut(trk, base, end)
        if cols["t"]:
            meta = trk.get("meta") or {}
            cols["meta"] = {k: meta[k] for k in META_KEYS if k in meta}
            # The page reads the hex only as "matched or not", for its chip and filter.
            cols["meta"]["adsb_hex"] = ADSB_MATCHED if meta.get("adsb_hex") else None
            if meta.get("stitch_id"):
                cols["meta"]["stitch_id"] = anon_id(meta["stitch_id"])
            tracks[anon_id(tid)] = cols
    if len(tracks) != sum(1 for t in snap["tracks"].values() if cut(t, base, end)["t"]):
        sys.exit("two track ids collide once the date is stripped")

    clip = {
        "base": NEUTRAL_BASE_MS,
        "play_from": start - base,
        "play_to": end - base,
        "detections": detections,
        "tracks": tracks,
    }
    with open(args.out, "w") as f:
        json.dump(clip, f, separators=(",", ":"))

    n_det = sum(len(c["t"]) for c in detections.values())
    n_adsb = sum(1 for t in tracks.values() if t["meta"]["adsb_hex"])
    when = dt.datetime.fromtimestamp(start / 1000, dt.UTC).strftime("%Y-%m-%d %H:%M")
    # The real start goes to the terminal only, never into the clip.
    print(f"{args.out}: recorded {when}Z, {args.minutes} min after {args.preroll} min preroll, "
          f"{len(tracks)} tracks ({n_adsb} ADS-B matched), {n_det} detections")


if __name__ == "__main__":
    main()
