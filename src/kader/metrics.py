"""KII components and scores: the Python reference implementation.

sql/03_views.sql implements the same rules; tests/test_reconciliation.py
checks that both give the same numbers within 0.01.

Rules (also in docs/methodology):
  analysis set = long (> SHORT_MAX_SECONDS), not live, published inside
                 [window_start, window_end], views > 0, likes and comments
                 not NULL
  E = median((likes + comments) / views)
  R = median(views)
  M = median(views, recent 90 days) / median(views, older)
  C = 0.5 * 1/(1 + CV of upload gaps) + 0.5 * active_months / window_months
  S = (positive - negative) / valid comments
  score = PERCENT_RANK among eligible channels * 100
  KII = sum(weight * score) / sum(weight of the non-NULL scores)
"""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import settings as S

COMPONENTS = ["E", "R", "M", "C", "S"]


def analysis_set(videos: pd.DataFrame, stats: pd.DataFrame, window_start: date,
                 window_end: date) -> pd.DataFrame:
    v = videos.merge(stats, on="video_id", how="inner")
    pub = pd.to_datetime(v["published_at"])
    keep = ((v["is_short"] == 0) & (v["was_live"] == 0)
            & (pub.dt.date >= window_start) & (pub.dt.date <= window_end)
            & (v["views"] > 0) & v["likes"].notna() & v["comments"].notna())
    v = v[keep].copy()
    v["published_at"] = pd.to_datetime(v["published_at"])
    v["engagement"] = (v["likes"] + v["comments"]) / v["views"]
    return v


def channel_components(videos: pd.DataFrame, stats: pd.DataFrame, sentiment: pd.DataFrame | None,
                       window_start: date, window_end: date) -> pd.DataFrame:
    v = analysis_set(videos, stats, window_start, window_end)
    recent_from = pd.Timestamp(window_end - timedelta(days=S.RECENT_DAYS))
    window_months = (window_end.year - window_start.year) * 12 + window_end.month - window_start.month + 1

    rows = []
    for cid, g in v.groupby("channel_id"):
        g = g.sort_values("published_at")
        recent = g[g["published_at"].dt.normalize() > recent_from]
        older = g[g["published_at"].dt.normalize() <= recent_from]
        gaps = g["published_at"].diff().dt.total_seconds().dropna() / 86400
        cv = gaps.std(ddof=1) / gaps.mean() if len(gaps) >= 2 and gaps.mean() > 0 else np.nan
        active = g["published_at"].dt.to_period("M").nunique()
        m = (recent["views"].median() / older["views"].median()
             if len(recent) >= S.MIN_RECENT_VIDEOS and len(older) >= S.MIN_OLDER_VIDEOS else np.nan)
        rows.append({
            "channel_id": cid, "n_videos": len(g), "n_recent": len(recent), "n_older": len(older),
            "E_raw": g["engagement"].median(), "R_raw": g["views"].median(), "M_raw": m,
            "C_raw": (0.5 * (1 / (1 + cv)) + 0.5 * active / window_months) if not np.isnan(cv) else np.nan,
            "active_months": active, "gap_cv": cv,
        })
    comp = pd.DataFrame(rows)
    if comp.empty:
        return comp

    comp["S_raw"] = np.nan
    comp["n_valid_comments"] = 0
    if sentiment is not None and not sentiment.empty:
        s = sentiment[sentiment["label"].isin(["positive", "negative", "neutral"])]
        agg = s.groupby("channel_id")["label"].agg(
            n="size", pos=lambda x: (x == "positive").sum(), neg=lambda x: (x == "negative").sum())
        agg["S_raw"] = (agg["pos"] - agg["neg"]) / agg["n"]
        comp = comp.drop(columns=["S_raw", "n_valid_comments"]).merge(
            agg[["S_raw", "n"]].rename(columns={"n": "n_valid_comments"}),
            left_on="channel_id", right_index=True, how="left")
        comp.loc[comp["n_valid_comments"].fillna(0) < S.MIN_VALID_COMMENTS, "S_raw"] = np.nan
        comp["n_valid_comments"] = comp["n_valid_comments"].fillna(0).astype(int)

    comp["is_eligible"] = (comp["n_videos"] >= S.MIN_VIDEOS).astype(int)
    elig = comp["is_eligible"] == 1
    for c in COMPONENTS:
        comp[f"{c}_score"] = np.nan
        mask = elig & comp[f"{c}_raw"].notna()
        comp.loc[mask, f"{c}_score"] = percent_rank(comp.loc[mask, f"{c}_raw"]) * 100
    return comp


def percent_rank(x: pd.Series) -> pd.Series:
    """Same as SQL PERCENT_RANK(): (rank - 1) / (n - 1), ties share the lowest rank."""
    n = len(x)
    if n <= 1:
        return pd.Series(0.0, index=x.index)
    return (x.rank(method="min") - 1) / (n - 1)


def kii(components: pd.DataFrame, profiles: dict[str, dict[str, float]] | None = None) -> pd.DataFrame:
    profiles = profiles or S.PROFILES
    elig = components[components["is_eligible"] == 1]
    out = []
    for name, weights in profiles.items():
        num = sum(weights[c] * elig[f"{c}_score"].fillna(0) for c in S.KII_COMPONENTS)
        den = sum(weights[c] * elig[f"{c}_score"].notna() for c in S.KII_COMPONENTS)
        part = pd.DataFrame({"channel_id": elig["channel_id"], "profile": name, "kii": num / den})
        part["rank"] = part["kii"].round(6).rank(method="min", ascending=False).astype(int)
        out.append(part)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()
