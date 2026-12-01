"""Step 5c: measure the sentiment model against the human gold set.

Reads the two labelled files in data/gold/ (gold_set_<name>.xlsx) and the
model output (data/processed/comment_sentiment.csv). Reports:
  - agreement between the two people (Cohen's kappa)
  - macro-F1 of the model on the comments both people agreed on
    (positive / negative / neutral only)
  - the gate decision for S

Usage:  python scripts/05c_evaluate_sentiment.py
Writes: data/gold/sentiment_report.md
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402

LABELS = ["positive", "negative", "neutral"]


def cohen_kappa(a: pd.Series, b: pd.Series) -> float:
    cats = sorted(set(a) | set(b))
    n = len(a)
    po = (a.values == b.values).mean()
    pe = sum((a == k).sum() / n * (b == k).sum() / n for k in cats)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def macro_f1(truth: pd.Series, pred: pd.Series) -> tuple[float, dict]:
    per = {}
    for k in LABELS:
        tp = ((pred == k) & (truth == k)).sum()
        fp = ((pred == k) & (truth != k)).sum()
        fn = ((pred != k) & (truth == k)).sum()
        p = tp / (tp + fp) if tp + fp else 0.0
        r = tp / (tp + fn) if tp + fn else 0.0
        per[k] = 2 * p * r / (p + r) if p + r else 0.0
    return sum(per.values()) / len(per), per


def main() -> None:
    files = sorted((S.DATA / "gold").glob("gold_set_*.xlsx"))
    if len(files) != 2:
        raise SystemExit(f"need exactly 2 labelled files in data/gold, found {len(files)}")
    a, b = (pd.read_excel(f)[["comment_id", "label"]] for f in files)
    for df in (a, b):
        df["label"] = df["label"].astype(str).str.strip().str.lower()
    g = a.merge(b, on="comment_id", suffixes=("_a", "_b"))
    g = g[(g["label_a"] != "nan") & (g["label_b"] != "nan")]
    kappa = cohen_kappa(g["label_a"], g["label_b"])

    agreed = g[(g["label_a"] == g["label_b"]) & g["label_a"].isin(LABELS)]
    model = pd.read_csv(S.PROCESSED / "comment_sentiment.csv")
    m = agreed.merge(model, on="comment_id")
    f1, per = macro_f1(m["label_a"], m["label"])
    gate = ("S enters KII at full weight" if f1 >= 0.70 else
            "S enters KII at weight 10 with a written caveat" if f1 >= 0.60 else
            "S stays out of KII and is shown as a separate indicator")

    lines = [
        "# Sentiment model check", "",
        f"- Labelled by both people: {len(g)} comments ({files[0].stem} vs {files[1].stem})",
        f"- Agreement between people, Cohen's kappa: {kappa:.3f} (0.61+ is 'substantial', Landis and Koch 1977)",
        f"- Comments both agreed on (positive/negative/neutral): {len(agreed)}",
        f"- Model macro-F1 on those: {f1:.3f}",
        "- F1 per class: " + ", ".join(f"{k} {v:.3f}" for k, v in per.items()),
        f"- Decision: {gate}",
    ]
    (S.DATA / "gold" / "sentiment_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
