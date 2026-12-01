"""Step 6: how stable is the ranking when the weights change?

Draws 10,000 weight sets from a Dirichlet distribution centred on the
Balanced profile (concentration 20, so most draws stay near it but every
weight moves), recomputes KII for every eligible channel each time, and
records each channel's rank.

Writes data/processed/monte_carlo.csv:
  channel_id, share_rank1, share_top3, share_top10, median_rank, p5_rank, p95_rank

Usage:  python scripts/06_monte_carlo.py [--draws 10000] [--seed 2026]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402

COMPONENTS = ["E", "R", "M", "C", "S"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draws", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--concentration", type=float, default=20.0)
    args = ap.parse_args()

    comp = pd.read_csv(S.PROCESSED / "channel_components.csv")
    comp = comp[comp["is_eligible"] == 1].reset_index(drop=True)
    scores = comp[[f"{c}_score" for c in COMPONENTS]].to_numpy(dtype=float)     # n x 5
    present = ~np.isnan(scores)
    scores = np.nan_to_num(scores)
    used = present.any(axis=0)                     # drop a component nobody has (e.g. S)

    base = np.array([S.PROFILES["Balanced"][c] for c in COMPONENTS], dtype=float)
    base = base[used] / base[used].sum()
    rng = np.random.default_rng(args.seed)
    w = rng.dirichlet(base * args.concentration, size=args.draws)            # d x k

    sc, pr = scores[:, used], present[:, used].astype(float)
    kii = (sc @ w.T) / (pr @ w.T)                                            # n x d
    ranks = (-kii).argsort(axis=0).argsort(axis=0) + 1                       # 1 = best

    out = pd.DataFrame({
        "channel_id": comp["channel_id"],
        "share_rank1": (ranks == 1).mean(axis=1),
        "share_top3": (ranks <= 3).mean(axis=1),
        "share_top10": (ranks <= 10).mean(axis=1),
        "median_rank": np.median(ranks, axis=1),
        "p5_rank": np.percentile(ranks, 5, axis=1),
        "p95_rank": np.percentile(ranks, 95, axis=1),
    }).sort_values("median_rank")
    out.to_csv(S.PROCESSED / "monte_carlo.csv", index=False, encoding="utf-8")
    top = out.head(5).merge(comp[["channel_id", "channel_name"]])
    print(f"{args.draws} weight sets over components {[c for c, u in zip(COMPONENTS, used) if u]}")
    print(top[["channel_name", "share_rank1", "share_top3", "median_rank"]].to_string(index=False))


if __name__ == "__main__":
    main()
