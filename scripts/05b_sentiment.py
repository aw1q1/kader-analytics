"""Step 5b: label every sampled comment with an Arabic sentiment model.

Model: CAMeL-Lab/bert-base-arabic-camelbert-da-sentiment (dialectal Arabic,
labels positive / negative / neutral). Comments that are spam, have fewer
than 3 words, or are mostly not Arabic get "unclassifiable" and are left out
of S.

Writes data/processed/comment_sentiment.csv (comment_id, label, score).
Set HF_HOME to a folder on D: first; the model is about 450 MB.

Usage:  python scripts/05b_sentiment.py [--limit N]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402

MODEL = "CAMeL-Lab/bert-base-arabic-camelbert-da-sentiment"
ARABIC = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-z]")
DIACRITICS = re.compile(r"[ً-ْـ]")       # tashkeel and tatweel
REPEAT = re.compile(r"(.)\1{2,}")                         # "حلوووو" -> "حلوو"


def normalize(text: str) -> str:
    t = DIACRITICS.sub("", text)
    t = re.sub("[إأآا]", "ا", t)
    t = t.replace("ى", "ي").replace("ة", "ه")
    return REPEAT.sub(r"\1\1", t).strip()


def classifiable(text: str) -> bool:
    if len(text.split()) < 3:
        return False
    return len(ARABIC.findall(text)) >= len(LATIN.findall(text))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--batch", type=int, default=64)
    args = ap.parse_args()

    from transformers import pipeline  # imported late: heavy

    c = pd.read_csv(S.PROCESSED / "fact_comment.csv", usecols=["comment_id", "text_clean", "is_spam"])
    if args.limit:
        c = c.head(args.limit)
    c["text_clean"] = c["text_clean"].fillna("").astype(str)
    ok = (c["is_spam"] == 0) & c["text_clean"].apply(classifiable)

    clf = pipeline("text-classification", model=MODEL, truncation=True, max_length=128)
    texts = c.loc[ok, "text_clean"].map(normalize).tolist()
    preds = []
    for i in range(0, len(texts), args.batch):
        preds += clf(texts[i:i + args.batch])
        if (i // args.batch) % 20 == 0:
            print(f"  {i + len(texts[i:i + args.batch])}/{len(texts)}", flush=True)

    c["label"], c["score"] = "unclassifiable", None
    c.loc[ok, "label"] = [p["label"].lower() for p in preds]
    c.loc[ok, "score"] = [round(p["score"], 4) for p in preds]
    c[["comment_id", "label", "score"]].to_csv(S.PROCESSED / "comment_sentiment.csv", index=False, encoding="utf-8")
    print(c["label"].value_counts().to_string())


if __name__ == "__main__":
    main()
