"""Step 5a: draw the 200-comment gold set for manual labelling.

Takes a stratified random sample (about 33 per category, spam and empty
comments left out) from data/processed/fact_comment.csv and writes one
Excel file per labeller. Each labeller fills the `label` column alone,
without looking at the other file.

Labels: positive, negative, neutral, unclassifiable
(unclassifiable = under 3 words, Arabizi, another language, or no clear meaning)

Usage:  python scripts/05_make_gold_set.py --labellers Adham Marwan
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402

SIZE = 200
SEED = 2026


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--labellers", nargs="+", default=["Adham", "Marwan"])
    args = ap.parse_args()

    comments = pd.read_csv(S.PROCESSED / "fact_comment.csv")
    channels = pd.read_csv(S.PROCESSED / "dim_channel.csv", usecols=["channel_id", "category_code"])
    c = comments.merge(channels, on="channel_id")
    c = c[(c["is_spam"] == 0) & c["text_clean"].fillna("").str.strip().ne("")]

    per_cat = SIZE // c["category_code"].nunique() + 1
    shuffled = c.sample(frac=1, random_state=SEED)
    sample = shuffled.groupby("category_code").head(per_cat).head(SIZE)
    sheet = sample[["comment_id", "category_code", "text_clean"]].rename(columns={"text_clean": "comment"})
    sheet["label"] = ""

    out_dir = S.DATA / "gold"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in args.labellers:
        path = out_dir / f"gold_set_{name}.xlsx"
        sheet.to_excel(path, index=False)
        print(f"wrote {path} ({len(sheet)} comments)")


if __name__ == "__main__":
    main()
