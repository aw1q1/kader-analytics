"""Step 1: build the channel candidate list.

Sources: the checked seed list (data/seeds/channel_seeds.csv) plus two
YouTube searches per category. For each candidate we pull public channel
statistics and the date of the latest upload, flag channels that break a
rule, and pre-select 10 per category (top 7 by subscribers + top 3 from
the 100K-1M band). The lead reviews the `include` column in Excel and
saves the result as data/channel_master.xlsx.

Usage:  python scripts/01_discover_channels.py [--no-search]
Quota:  about 1,200 units with search, about 60 without.
"""
from __future__ import annotations

import argparse
import logging
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402
from kader.youtube import YouTubeClient, load_api_key  # noqa: E402

ARABIC = re.compile(r"[؀-ۿ]")
LETTER = re.compile(r"[A-Za-z؀-ۿ]")


def arabic_share(text: str) -> float:
    letters = LETTER.findall(text or "")
    return round(len(ARABIC.findall(text or "")) / len(letters), 2) if letters else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-search", action="store_true", help="use the seed list only")
    ap.add_argument("--categories", nargs="+", help="only these categories (e.g. S5); "
                    "new candidates are added to the existing file")
    ap.add_argument("--skip-queries", nargs="*", default=[], help="queries already run")
    args = ap.parse_args()
    cats = args.categories or list(S.CATEGORIES)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    yt = YouTubeClient(load_api_key(S.ROOT))
    out = S.CANDIDATES / "channel_candidates.xlsx"
    existing = pd.read_excel(out, dtype={"channel_id": str}) if args.categories and out.exists() else None

    seeds = pd.read_csv(S.SEEDS, dtype=str).fillna("")
    origin: dict[str, tuple[str, str, str]] = {}   # channel_id -> (category, source, note)
    for row in seeds.itertuples():
        if row.category_code in cats:
            origin[row.channel_id] = (row.category_code, "seed", row.note)

    if not args.no_search:
        for code in cats:
            for q in S.CATEGORIES[code]["queries"]:
                if q in args.skip_queries:
                    continue
                for cid in yt.search_channels(q):
                    origin.setdefault(cid, (code, f"search: {q}", ""))
                logging.info("searched %s %r, %d candidates so far", code, q, len(origin))

    if existing is not None:   # do not refetch channels we already have
        for cid in set(existing["channel_id"]) & set(origin):
            origin.pop(cid)

    rows = []
    for ch in yt.channels(list(origin)):
        sn, st, cd = ch["snippet"], ch.get("statistics", {}), ch.get("contentDetails", {})
        uploads = cd.get("relatedPlaylists", {}).get("uploads")
        recent = yt.recent_uploads(uploads) if uploads else []
        last = recent[0][0] if recent else None
        code, source, note = origin[ch["id"]]
        hidden = st.get("hiddenSubscriberCount", False)
        subs = None if hidden else int(st.get("subscriberCount", 0))
        titles = " | ".join(t for _, t in recent)
        text = f"{sn.get('title', '')} {sn.get('description', '')} {titles}"
        rows.append({
            "include": 0,
            "category_code": code,
            "category_name": S.CATEGORIES[code]["name_en"],
            "channel_name": sn.get("title", ""),
            "handle": sn.get("customUrl", ""),
            "channel_id": ch["id"],
            "url": f"https://www.youtube.com/channel/{ch['id']}",
            "subscribers": subs,
            "total_views": int(st.get("viewCount", 0)),
            "video_count": int(st.get("videoCount", 0)),
            "country": sn.get("country", ""),
            "last_upload": (last or "")[:10],
            "arabic_share": arabic_share(text),
            "latest_titles": titles,
            "description": (sn.get("description", "") or "").replace("\n", " ")[:200],
            "source": source,
            "note": note,
        })
    df = pd.DataFrame(rows)
    if existing is not None:
        df = pd.concat([existing.drop(columns=["flags", "pick_type"], errors="ignore"), df],
                       ignore_index=True)
        df.loc[df["category_code"].isin(cats), "include"] = 0

    # ---- rule flags --------------------------------------------------------
    low = df["subscribers"].fillna(0) < S.MIN_SUBSCRIBERS
    inactive = df["last_upload"].fillna("") < S.ACTIVE_SINCE.isoformat()
    not_arabic = df["arabic_share"] < S.MIN_ARABIC_SHARE
    text = (df["channel_name"].fillna("").astype(str) + " "
            + df["description"].fillna("").astype(str)).str.lower()
    excluded = text.apply(lambda t: next((k for k in S.EXCLUDE_KEYWORDS if k in t), ""))
    df["flags"] = [
        ", ".join(f for f, on in (("under 100K", a), ("inactive", b), ("not Arabic", c),
                                   (f"keyword: {d}" if d else "", bool(d))) if on)
        for a, b, c, d in zip(low, inactive, not_arabic, excluded)
    ]
    ok = df["flags"] == ""
    if "pick_type" not in df:
        df["pick_type"] = ""

    # ---- pre-selection: top 7 + 3 from the 100K-1M band per category -------
    for code in cats:
        pool = df[ok & (df["category_code"] == code)].sort_values("subscribers", ascending=False)
        top = pool.head(S.PICK_TOP)
        mid = pool[~pool.index.isin(top.index) & pool["subscribers"].between(S.MIN_SUBSCRIBERS, 999_999)]
        df.loc[top.index, "include"] = 1
        df.loc[mid.head(S.PICK_MID).index, "include"] = 1
        df.loc[top.index, "pick_type"] = "top"
        df.loc[mid.head(S.PICK_MID).index, "pick_type"] = "mid-tier"

    df = df.sort_values(["category_code", "include", "subscribers"], ascending=[True, False, False])
    S.CANDIDATES.mkdir(parents=True, exist_ok=True)
    df.to_excel(out, index=False)
    picked = df.groupby("category_code")["include"].sum().to_dict()
    logging.info("wrote %s (%d candidates); pre-selected per category: %s", out, len(df), picked)
    logging.info("quota used: %d units", yt.units_used)
    print(f"\nNext: open {out}, fix the `include` column (1 = keep), then save it as {S.CHANNEL_MASTER}")


if __name__ == "__main__":
    main()
