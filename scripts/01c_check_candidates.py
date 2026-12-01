"""Step 1c: check candidate channels against the eligibility rules before the full pull.

For every channel in the review workbook's category sheets (or rows added
by hand with only a name and a youtube.com/@handle link), it reads up to
150 latest uploads and reports:
  long_in_window   long (> 3 min), non-live videos in the analysis window
  recent_long      of those, how many in the last 90 days of the window
  shorts_share     share of Shorts among the uploads read
  live_share       share of live streams among the uploads read
  arabic_titles    share of titles written mostly in Arabic
  median_views     median views of the long videos read
  sample_titles    5 long-video titles, to judge the category
  would_qualify    1 if the channel already meets the eligibility rule

Usage:  python scripts/01c_check_candidates.py <review workbook> [--freeze YYYY-MM-DD]
Writes: data/candidates/candidate_checks.csv
Quota:  up to 7 units per channel.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402
from kader.durations import iso_duration_seconds  # noqa: E402
from kader.youtube import YouTubeClient, load_api_key  # noqa: E402

ARABIC = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-z]")
HANDLE = re.compile(r"youtube\.com/(@[^/?\s]+)")


def mostly_arabic(title: str) -> bool:
    a, l = len(ARABIC.findall(title)), len(LATIN.findall(title))
    return a > 0 and a >= l


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("workbook")
    ap.add_argument("--freeze", default=date.today().isoformat())
    args = ap.parse_args()
    freeze = date.fromisoformat(args.freeze)
    window_end = freeze - timedelta(days=S.MATURITY_DAYS)
    recent_from = window_end - timedelta(days=S.RECENT_DAYS)

    sheets = pd.read_excel(args.workbook, sheet_name=None, dtype={"channel_id": str})
    rows = pd.concat([df.assign(sheet=name) for name, df in sheets.items()
                      if name not in ("README", "Flagged")], ignore_index=True)
    rows = rows[rows["channel_name"].notna()]
    yt = YouTubeClient(load_api_key(S.ROOT))

    # rows added by hand: a name plus a link somewhere in the row
    for i, r in rows[rows["channel_id"].isna()].iterrows():
        text = " ".join(str(v) for v in r.values)
        m = HANDLE.search(text)
        cid = yt.channel_id_for_handle(m.group(1)) if m else None
        rows.loc[i, "channel_id"] = cid
        rows.loc[i, "category_code"] = r["sheet"][:2]
        rows.loc[i, "include"] = 1
        rows.loc[i, "source"] = "added by lead"
        print(f"resolved {r['channel_name']}: {m.group(1) if m else 'no link'} -> {cid}")
    rows = rows[rows["channel_id"].notna()].drop_duplicates("channel_id")

    meta = {c["id"]: c for c in yt.channels(rows["channel_id"].tolist())}
    out = []
    for r in rows.itertuples():
        ch = meta.get(r.channel_id)
        if not ch:
            continue
        uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        ids, token = [], None
        for _ in range(3):
            data = yt.get("playlistItems", part="contentDetails", playlistId=uploads,
                          maxResults=50, pageToken=token)
            ids += [it["contentDetails"]["videoId"] for it in data.get("items", [])]
            token = data.get("nextPageToken")
            if not token:
                break
        vids = yt.videos(ids)
        long_in, recent, shorts, live, ar, views, titles = 0, 0, 0, 0, 0, [], []
        for v in vids:
            secs = iso_duration_seconds(v.get("contentDetails", {}).get("duration")) or 0
            pub = date.fromisoformat(v["snippet"]["publishedAt"][:10])
            is_live = "liveStreamingDetails" in v
            is_short = secs <= S.SHORT_MAX_SECONDS
            shorts += is_short
            live += is_live
            ar += mostly_arabic(v["snippet"]["title"])
            st = v.get("statistics", {})
            if not is_short and not is_live:
                if "viewCount" in st:
                    views.append(int(st["viewCount"]))
                if len(titles) < 5:
                    titles.append(v["snippet"]["title"])
                if S.WINDOW_START <= pub <= window_end and "likeCount" in st and "commentCount" in st:
                    long_in += 1
                    recent += pub > recent_from
        n = max(len(vids), 1)
        st = ch.get("statistics", {})
        out.append({
            "category_code": r.category_code, "include": r.include, "channel_name": ch["snippet"]["title"],
            "channel_id": r.channel_id, "handle": ch["snippet"].get("customUrl", ""),
            "subscribers": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0)),
            "country": ch["snippet"].get("country", ""), "uploads_read": len(vids),
            "long_in_window": long_in, "recent_long": recent, "older_long": long_in - recent,
            "shorts_share": round(shorts / n, 2), "live_share": round(live / n, 2),
            "arabic_titles": round(ar / n, 2),
            "median_views": int(pd.Series(views).median()) if views else None,
            "would_qualify": int(long_in >= S.MIN_VIDEOS),
            "has_momentum": int(recent >= S.MIN_RECENT_VIDEOS and long_in - recent >= S.MIN_OLDER_VIDEOS),
            "sample_titles": " | ".join(titles), "source": r.source, "review_note": r.review_note,
        })
    df = pd.DataFrame(out)
    path = S.CANDIDATES / "candidate_checks.csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"wrote {path} ({len(df)} channels), quota used {yt.units_used}")


if __name__ == "__main__":
    main()
