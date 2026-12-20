"""Silver step 5: event builder (backend/backendDocs/02 § 2.5): site × time windows and image sequences."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta


def build_events(media: list[dict], window_min: int = 10, burst_gap_s: int = 10) -> list[dict]:
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for m in media:
        if m.get("quarantined") or m.get("dup_of"):
            continue
        site = m.get("site_id") or m.get("device_id") or m["source"]
        if not m.get("recorded_at"):
            groups[(site, "undated")].append(m)
            continue
        t = datetime.fromisoformat(m["recorded_at"])
        start = t.replace(minute=t.minute // window_min * window_min, second=0, microsecond=0)
        groups[(site, start.isoformat())].append(m)

    events = []
    for (site, start), items in sorted(groups.items()):
        if start == "undated":
            eid, end = f"ev_{site}_undated", None
        else:
            s = datetime.fromisoformat(start)
            eid = f"ev_{site}_{s:%Y%m%d%H%M}"
            end = s + timedelta(minutes=window_min)
        seqs = []
        imgs = sorted(
            (m for m in items if m["modality"] == "image" and m.get("recorded_at")),
            key=lambda m: (m.get("device_id") or "", m["recorded_at"]),
        )
        cur, last_cam, last_t = [], None, None
        for m in imgs:
            t = datetime.fromisoformat(m["recorded_at"])
            cam = m.get("device_id") or site
            if cur and (cam != last_cam or (t - last_t).total_seconds() > burst_gap_s):
                seqs.append(cur)
                cur = []
            cur.append(m["media_id"])
            last_cam, last_t = cam, t
        if cur:
            seqs.append(cur)
        events.append(
            {
                "event_id": eid,
                "site_id": site,
                "window_start": None if start == "undated" else start,
                "window_end": end.isoformat() if end else None,
                "media_ids": [m["media_id"] for m in items],
                "modalities_present": sorted({m["modality"] for m in items}),
                "image_sequences": seqs,
            }
        )
    return events
