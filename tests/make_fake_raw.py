"""Write fake raw JSON in the same shape the API returns, for offline tests.

Usage:  set KADER_DATA=<some temp folder>, then
        python tests/make_fake_raw.py
It creates <KADER_DATA>/raw/2026-12-01/ with 12 fake channels.
"""
from __future__ import annotations

import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402

FREEZE = "2026-12-01"
random.seed(7)


def iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> None:
    out = S.RAW / FREEZE
    out.mkdir(parents=True, exist_ok=True)
    (out / "run.json").write_text(json.dumps({"freeze_date": FREEZE, "window_start": "2026-01-01",
                                              "window_end": "2026-11-17"}), encoding="utf-8")
    cats = list(S.CATEGORIES)
    for i in range(12):
        cid = f"UCfake{i:02d}xxxxxxxxxxxxxxx"
        subs = random.choice([150_000, 600_000, 2_500_000, 12_000_000])
        n = random.randint(5, 60) if i else 4          # channel 0 is too small to be eligible
        start = datetime(2025, 12, 1, tzinfo=timezone.utc)
        videos, comments = [], {}
        for k in range(n):
            pub = start + timedelta(days=random.uniform(0, 365))
            views = int(random.lognormvariate(11, 1.2))
            short = random.random() < 0.2
            stats = {"viewCount": str(views), "commentCount": str(int(views * random.uniform(0.001, 0.01)))}
            if random.random() > 0.05:                  # some videos hide likes
                stats["likeCount"] = str(int(views * random.uniform(0.01, 0.08)))
            v = {"id": f"v{i:02d}{k:03d}xxxxx", "snippet": {"publishedAt": iso(pub), "title": f"فيديو رقم {k}\nسطر تاني"},
                 "contentDetails": {"duration": "PT45S" if short else f"PT{random.randint(5, 90)}M{random.randint(0, 59)}S"},
                 "statistics": stats}
            if random.random() < 0.05:
                v["liveStreamingDetails"] = {}
            videos.append(v)
        for v in videos[:5]:
            comments[v["id"]] = [{
                "id": f"c{v['id']}{j}", "_order": "relevance" if j % 2 else "time",
                "snippet": {"topLevelComment": {"snippet": {
                    "textOriginal": random.choice(["حلقة رائعة جدا", "مش عاجبني الكلام ده", "تمام", "شكرا يا باشا ❤️"]),
                    "publishedAt": v["snippet"]["publishedAt"], "likeCount": j,
                    "authorChannelId": {"value": f"UCauthor{j}"}}}}} for j in range(8)]
        channel = {"id": cid, "snippet": {"title": f"قناة تجربة {i}", "customUrl": f"@fake{i}", "country": "EG",
                                          "publishedAt": "2015-01-01T00:00:00Z", "thumbnails": {}},
                   "statistics": {"subscriberCount": str(subs), "viewCount": "1000000", "videoCount": str(n),
                                  "hiddenSubscriberCount": False},
                   "contentDetails": {"relatedPlaylists": {"uploads": "UU" + cid[2:]}}}
        (out / f"{cid}.json").write_text(json.dumps({
            "category_code": cats[i % 6], "pick_type": "top", "channel": channel,
            "videos": videos, "comments": comments, "comment_errors": {}}, ensure_ascii=False), encoding="utf-8")
    print(f"fake raw data written to {out}")


if __name__ == "__main__":
    main()
