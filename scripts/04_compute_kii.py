"""Step 4: compute KII components and scores in Python (the reference).

Reads data/processed/, writes data/processed/channel_components.csv and
data/processed/kii_python.csv. If data/processed/comment_sentiment.csv
exists (from step 5), S is included; otherwise S is NULL and the weights
are renormalised over E, R, M and C.

Usage:  python scripts/04_compute_kii.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402
from kader.metrics import channel_components, kii  # noqa: E402


def main() -> None:
    P = S.PROCESSED
    run = pd.read_csv(P / "cfg_run.csv").iloc[0]
    videos = pd.read_csv(P / "dim_video.csv")
    stats = pd.read_csv(P / "fact_video_stats.csv")
    channels = pd.read_csv(P / "dim_channel.csv")
    sentiment = None
    if (P / "comment_sentiment.csv").exists():
        sent = pd.read_csv(P / "comment_sentiment.csv")
        comments = pd.read_csv(P / "fact_comment.csv", usecols=["comment_id", "channel_id", "is_spam"])
        sentiment = sent.merge(comments, on="comment_id")
        sentiment = sentiment[sentiment["is_spam"] == 0]

    comp = channel_components(videos, stats, sentiment,
                              date.fromisoformat(run["window_start"]), date.fromisoformat(run["window_end"]))
    comp = channels[["channel_id", "channel_name", "category_code", "subscribers", "size_tier"]].merge(
        comp, on="channel_id", how="left")
    comp["is_eligible"] = comp["is_eligible"].fillna(0).astype(int)
    scores = kii(comp)

    comp.to_csv(P / "channel_components.csv", index=False, encoding="utf-8")
    scores.to_csv(P / "kii_python.csv", index=False, encoding="utf-8")

    print(f"eligible channels: {int(comp['is_eligible'].sum())} of {len(comp)}")
    top = (scores[scores["profile"] == "Balanced"].merge(comp[["channel_id", "channel_name", "category_code"]])
           .sort_values("rank").head(10))
    print(top[["rank", "channel_name", "category_code", "kii"]].to_string(index=False))


if __name__ == "__main__":
    main()
