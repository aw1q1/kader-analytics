"""Step 2: pull the raw data for every channel with include = 1.

Reads data/channel_master.xlsx, then for each channel saves one JSON file
under data/raw/<freeze_date>/ with the channel, every upload published
since WINDOW_START (with statistics) and a comment sample. A channel that
already has a file is skipped, so the script can be rerun after a crash
or a quota stop and it continues where it stopped.

Usage:  python scripts/02_collect_data.py [--freeze YYYY-MM-DD]
Quota:  about 25-40 units per channel.
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402
from kader.durations import iso_duration_seconds  # noqa: E402
from kader.youtube import QuotaExceeded, YouTubeClient, load_api_key  # noqa: E402


def pick_comment_videos(videos: list[dict], window_end: date, k: int) -> list[str]:
    """Pick k long, non-live, in-window videos spread evenly over time."""
    pool = []
    for v in videos:
        published = v["snippet"]["publishedAt"][:10]
        secs = iso_duration_seconds(v.get("contentDetails", {}).get("duration"))
        if (S.WINDOW_START.isoformat() <= published <= window_end.isoformat()
                and secs and secs > S.SHORT_MAX_SECONDS and "liveStreamingDetails" not in v
                and v.get("statistics", {}).get("commentCount") not in (None, "0")):
            pool.append((published, v["id"]))
    pool.sort()
    if len(pool) <= k:
        return [vid for _, vid in pool]
    step = (len(pool) - 1) / (k - 1)
    return [pool[round(i * step)][1] for i in range(k)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze", default=date.today().isoformat())
    args = ap.parse_args()
    freeze = date.fromisoformat(args.freeze)
    window_end = freeze - timedelta(days=S.MATURITY_DAYS)

    out_dir = S.RAW / freeze.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    S.LOGS.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(S.LOGS / f"collect_{freeze}.log", encoding="utf-8")])

    master = pd.read_excel(S.CHANNEL_MASTER, dtype={"channel_id": str})
    master = master[master["include"] == 1]
    logging.info("%d channels to collect, freeze %s, window %s..%s",
                 len(master), freeze, S.WINDOW_START, window_end)

    yt = YouTubeClient(load_api_key(S.ROOT))
    (out_dir / "run.json").write_text(json.dumps({
        "freeze_date": freeze.isoformat(), "window_start": S.WINDOW_START.isoformat(),
        "window_end": window_end.isoformat(), "started_at": datetime.now(timezone.utc).isoformat(),
    }, indent=2), encoding="utf-8")

    since = f"{S.WINDOW_START.isoformat()}T00:00:00Z"
    try:
        for row in master.itertuples():
            target = out_dir / f"{row.channel_id}.json"
            if target.exists():
                logging.info("skip %s (already collected)", row.channel_name)
                continue
            channel = yt.channels([row.channel_id])
            if not channel:
                logging.warning("channel %s not found", row.channel_id)
                continue
            uploads = channel[0]["contentDetails"]["relatedPlaylists"]["uploads"]
            ids = [it["contentDetails"]["videoId"] for it in yt.uploads_since(uploads, since)]
            videos = yt.videos(ids)

            comments, errors = {}, {}
            for vid in pick_comment_videos(videos, window_end, S.COMMENT_VIDEOS_PER_CHANNEL):
                seen, items = set(), []
                for order in ("relevance", "time"):
                    got, err = yt.comments(vid, order, S.COMMENTS_PER_ORDER)
                    if err:
                        errors[vid] = err
                    for c in got:
                        if c["id"] not in seen:
                            seen.add(c["id"])
                            c["_order"] = order
                            items.append(c)
                comments[vid] = items

            target.write_text(json.dumps({
                "category_code": row.category_code,
                "pick_type": getattr(row, "pick_type", ""),
                "collected_at": datetime.now(timezone.utc).isoformat(),
                "channel": channel[0], "videos": videos,
                "comments": comments, "comment_errors": errors,
            }, ensure_ascii=False), encoding="utf-8")
            logging.info("%-35s %4d videos, %4d comments, quota so far %d",
                         row.channel_name[:35], len(videos),
                         sum(len(v) for v in comments.values()), yt.units_used)
    except QuotaExceeded as exc:
        logging.error("quota stop: %s. Rerun tomorrow (quota resets at midnight Pacific) "
                      "or with another key; finished channels are kept.", exc)
        sys.exit(2)
    logging.info("done. quota used this run: %d units", yt.units_used)


if __name__ == "__main__":
    main()
