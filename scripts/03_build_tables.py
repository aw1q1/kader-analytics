"""Step 3: turn the raw JSON into clean star-schema tables (CSV, UTF-8).

Writes to data/processed/:
  cfg_run, dim_category, dim_channel, dim_video, dim_date, dim_profile,
  fact_video_stats, fact_comment, and data_quality_report.md

Missing likes or comments stay empty (NULL), never 0.

Usage:  python scripts/03_build_tables.py [--freeze YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402
from kader.durations import iso_duration_seconds  # noqa: E402

URL = re.compile(r"https?://|www\.", re.I)
SPACE = re.compile(r"\s+")


def clean_text(t: str | None) -> str:
    return SPACE.sub(" ", (t or "")).strip()


def to_int(v) -> int | None:
    return int(v) if v not in (None, "") else None


def author_hash(channel_id: str | None) -> str | None:
    if not channel_id:
        return None
    return hashlib.sha256(f"kader-2026:{channel_id}".encode()).hexdigest()[:16]


def latest_raw_dir() -> Path:
    dirs = sorted(p for p in S.RAW.iterdir() if p.is_dir())
    if not dirs:
        raise SystemExit("No raw data found. Run scripts/02_collect_data.py first.")
    return dirs[-1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--freeze")
    args = ap.parse_args()
    raw_dir = S.RAW / args.freeze if args.freeze else latest_raw_dir()
    run = json.loads((raw_dir / "run.json").read_text(encoding="utf-8"))
    window_start = date.fromisoformat(run["window_start"])
    window_end = date.fromisoformat(run["window_end"])
    freeze = run["freeze_date"]

    channels, videos, stats, comments = [], [], [], []
    for f in sorted(raw_dir.glob("UC*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        ch, sn, st = d["channel"], d["channel"]["snippet"], d["channel"].get("statistics", {})
        hidden = st.get("hiddenSubscriberCount", False)
        subs = None if hidden else to_int(st.get("subscriberCount"))
        channels.append({
            "channel_id": ch["id"], "channel_name": clean_text(sn.get("title")),
            "handle": sn.get("customUrl", ""), "category_code": d["category_code"],
            "country": sn.get("country", ""), "subscribers": subs, "hidden_subscribers": int(hidden),
            "total_views": to_int(st.get("viewCount")), "video_count": to_int(st.get("videoCount")),
            "channel_published_at": sn.get("publishedAt", "")[:19].replace("T", " "),
            "size_tier": S.size_tier(subs), "is_podcast": int(d["category_code"] == "S1"),
            "pick_type": d.get("pick_type") or "",
            "thumbnail_url": sn.get("thumbnails", {}).get("default", {}).get("url", ""),
        })
        for v in d["videos"]:
            vs, vst = v["snippet"], v.get("statistics", {})
            secs = iso_duration_seconds(v.get("contentDetails", {}).get("duration"))
            pub = vs["publishedAt"][:19].replace("T", " ")
            videos.append({
                "video_id": v["id"], "channel_id": ch["id"], "title": clean_text(vs.get("title")),
                "published_at": pub, "publish_date": pub[:10], "duration_s": secs,
                "is_short": int(secs is not None and secs <= S.SHORT_MAX_SECONDS),
                "was_live": int("liveStreamingDetails" in v),
                "in_window": int(window_start.isoformat() <= pub[:10] <= window_end.isoformat()),
            })
            stats.append({
                "video_id": v["id"], "snapshot_date": freeze,
                "views": to_int(vst.get("viewCount")), "likes": to_int(vst.get("likeCount")),
                "comments": to_int(vst.get("commentCount")),
            })
        for vid, items in d["comments"].items():
            for c in items:
                top = c["snippet"]["topLevelComment"]["snippet"]
                text = clean_text(top.get("textOriginal") or top.get("textDisplay"))
                comments.append({
                    "comment_id": c["id"], "video_id": vid, "channel_id": ch["id"],
                    "published_at": top.get("publishedAt", "")[:19].replace("T", " "),
                    "like_count": to_int(top.get("likeCount")),
                    "author_hash": author_hash(top.get("authorChannelId", {}).get("value")),
                    "sample_order": c.get("_order", ""), "text_clean": text,
                    "has_url": int(bool(URL.search(text))),
                })

    dim_channel = pd.DataFrame(channels)
    dim_video = pd.DataFrame(videos).drop_duplicates("video_id")
    fact_stats = pd.DataFrame(stats).drop_duplicates("video_id")
    fact_comment = pd.DataFrame(comments).drop_duplicates("comment_id")
    if not fact_comment.empty:
        # Spam: a link, the same person repeating the same text, or a long text
        # pasted 5+ times on one channel (short phrases like "ما شاء الله" repeat naturally).
        same_author = fact_comment.groupby(["channel_id", "author_hash", "text_clean"])["comment_id"].transform("size")
        same_text = fact_comment.groupby(["channel_id", "text_clean"])["comment_id"].transform("size")
        fact_comment["is_spam"] = ((fact_comment["has_url"] == 1) | (same_author >= 2)
                                   | ((same_text >= 5) & (fact_comment["text_clean"].str.len() >= 25))).astype(int)

    dim_category = pd.DataFrame([{"category_code": k, "name_en": v["name_en"], "name_ar": v["name_ar"]}
                                 for k, v in S.CATEGORIES.items()])
    dim_profile = pd.DataFrame([{"profile": p, "component": c, "weight": w}
                                for p, ws in S.PROFILES.items() for c, w in ws.items()])
    days = pd.date_range(window_start, date(window_start.year, 12, 31))
    dim_date = pd.DataFrame({
        "full_date": days.date, "year": days.year, "quarter": days.quarter, "month": days.month,
        "month_name": days.strftime("%b"), "day_of_week": days.strftime("%a"),
        "is_weekend_egypt": days.dayofweek.isin([4, 5]).astype(int),
        "is_ramadan": ((days.date >= S.RAMADAN_2026[0]) & (days.date <= S.RAMADAN_2026[1])).astype(int),
    })
    cfg_run = pd.DataFrame([{"freeze_date": freeze, "window_start": window_start.isoformat(),
                             "window_end": window_end.isoformat()}])

    # Keep counts as whole numbers in the CSV ("1234", not "1234.0"), with NULL as empty.
    int_cols = {"subscribers", "total_views", "video_count", "duration_s", "views", "likes",
                "comments", "like_count"}
    for df in (dim_channel, dim_video, fact_stats, fact_comment):
        for col in int_cols & set(df.columns):
            df[col] = df[col].astype("Int64")

    S.PROCESSED.mkdir(parents=True, exist_ok=True)
    tables = {"cfg_run": cfg_run, "dim_category": dim_category, "dim_channel": dim_channel,
              "dim_video": dim_video, "dim_date": dim_date, "dim_profile": dim_profile,
              "fact_video_stats": fact_stats, "fact_comment": fact_comment}
    for name, df in tables.items():
        df.to_csv(S.PROCESSED / f"{name}.csv", index=False, encoding="utf-8")

    write_quality_report(dim_channel, dim_video, fact_stats, fact_comment, run)
    print(f"tables written to {S.PROCESSED}")
    for name, df in tables.items():
        print(f"  {name:18s} {len(df):7d} rows")


def write_quality_report(ch, v, st, cm, run) -> None:
    j = v.merge(st, on="video_id")
    long_win = j[(j["in_window"] == 1) & (j["is_short"] == 0) & (j["was_live"] == 0)]
    lines = [
        f"# Data quality report, freeze {run['freeze_date']}",
        "",
        f"Window: {run['window_start']} to {run['window_end']}",
        "",
        f"- Channels: {len(ch)} ({int(ch['hidden_subscribers'].sum())} hide their subscriber count)",
        f"- Videos since window start: {len(v)}; in window: {int(v['in_window'].sum())}",
        f"- Shorts in window: {int(v.loc[v['in_window'] == 1, 'is_short'].sum())}; "
        f"live streams in window: {int(v.loc[v['in_window'] == 1, 'was_live'].sum())}",
        f"- Long, non-live videos in window: {len(long_win)}",
        f"- Of those, likes hidden (NULL): {int(long_win['likes'].isna().sum())}; "
        f"comments off (NULL): {int(long_win['comments'].isna().sum())}; "
        f"zero views: {int((long_win['views'] == 0).sum())}",
        f"- Comments sampled: {len(cm)}; flagged as spam: {int(cm['is_spam'].sum()) if len(cm) else 0}",
        "",
        "## Long, complete-stats videos per channel",
        "",
        "| channel | category | videos | shorts share | live share |",
        "|---|---|---|---|---|",
    ]
    win = v[v["in_window"] == 1]
    complete = long_win.dropna(subset=["likes", "comments"])
    complete = complete[complete["views"] > 0]
    for c in ch.sort_values(["category_code", "channel_name"]).itertuples():
        w = win[win["channel_id"] == c.channel_id]
        n = int((complete["channel_id"] == c.channel_id).sum())
        sh = w["is_short"].mean() if len(w) else 0
        lv = w["was_live"].mean() if len(w) else 0
        lines.append(f"| {c.channel_name} | {c.category_code} | {n} | {sh:.0%} | {lv:.0%} |")
    (S.PROCESSED / "data_quality_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
