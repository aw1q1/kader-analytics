"""Step 1b: turn the candidate list into a review workbook, then back.

build    -> data/candidates/KADER_channels_review.xlsx
            one sheet per category: the 10 pre-selected channels first,
            then the other candidates that pass the rules; a last sheet
            holds the candidates that broke a rule. Links are clickable.
finalize -> reads the reviewed workbook and writes data/channel_master.xlsx
            with every row where include = 1. The category_code column
            wins, so a row moved to another category by editing that
            cell is counted there.

Usage:  python scripts/01b_channel_review.py build
        python scripts/01b_channel_review.py finalize
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402

REVIEW = S.CANDIDATES / "KADER_channels_review.xlsx"
NOTES = S.CANDIDATES / "review_notes.csv"     # optional: channel_id,note
COLS = ["include", "category_code", "channel_name", "subscribers", "country", "last_upload",
        "latest_titles", "url", "arabic_share", "pick_type", "review_note", "flags", "source",
        "handle", "channel_id"]
FLAGGED = "Flagged"


def build() -> None:
    d = pd.read_excel(S.CANDIDATES / "channel_candidates.xlsx", dtype={"channel_id": str})
    d["review_note"] = ""
    if NOTES.exists():
        notes = pd.read_csv(NOTES, dtype=str).set_index("channel_id")["note"]
        d["review_note"] = d["channel_id"].map(notes).fillna("")
    d["flags"] = d["flags"].fillna("")
    d["pick_type"] = d["pick_type"].fillna("")
    ok = d["flags"] == ""

    with pd.ExcelWriter(REVIEW, engine="openpyxl") as xw:
        pd.DataFrame({"how to review": [
            "One sheet per category. The first 10 rows have include = 1 (the automatic pick).",
            "Open each link and check: is the creator Arab or is the main audience clearly Arab? Is the category right?",
            "Keep a channel: include = 1. Drop it: include = 0. Add a replacement from the rows below it: set include = 1.",
            "Wrong category: change category_code (S1..S6) on that row. The finalize step uses that cell.",
            "One channel per creator. Leave out news networks, music, kids, religion and politics.",
            "review_note is Claude's comment where something looked off. It is a hint, not a decision.",
            "When done, save the file and run: python scripts/01b_channel_review.py finalize",
        ]}).to_excel(xw, sheet_name="README", index=False)
        for code, cat in S.CATEGORIES.items():
            part = d[ok & (d["category_code"] == code)].sort_values(
                ["include", "subscribers"], ascending=[False, False])
            part[COLS].to_excel(xw, sheet_name=f"{code} {cat['name_en'][:24]}".replace("&", "and"), index=False)
        d[~ok].sort_values(["category_code", "subscribers"], ascending=[True, False])[COLS] \
            .to_excel(xw, sheet_name=FLAGGED, index=False)

    wb = load_workbook(REVIEW)
    head = PatternFill("solid", fgColor="0B2545")
    pick = PatternFill("solid", fgColor="F3E0D2")
    widths = {"A": 8, "B": 9, "C": 34, "D": 12, "E": 8, "F": 12, "G": 70, "H": 18,
              "I": 9, "J": 10, "K": 45, "L": 22, "M": 26, "N": 22, "O": 26}
    for ws in wb.worksheets:
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = head
        if ws.title == "README":
            ws.column_dimensions["A"].width = 120
            continue
        for col, w in widths.items():
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "D2"
        ws.auto_filter.ref = ws.dimensions
        for row in ws.iter_rows(min_row=2):
            url = row[7]
            if url.value:
                url.hyperlink = url.value
                url.value = "open channel"
                url.font = Font(color="0563C1", underline="single")
            row[3].number_format = "#,##0"
            row[6].alignment = Alignment(wrap_text=False)
            if row[0].value == 1:
                for c in row[:4]:
                    c.fill = pick
    wb.save(REVIEW)
    print(f"review workbook: {REVIEW}")


def finalize() -> None:
    path = Path(sys.argv[2]) if len(sys.argv) > 2 else REVIEW
    sheets = pd.read_excel(path, sheet_name=None, dtype={"channel_id": str})
    rows = pd.concat([df for name, df in sheets.items() if name != "README"], ignore_index=True)
    keep = rows[rows["include"] == 1].drop_duplicates("channel_id").copy()
    keep["category_name"] = keep["category_code"].map({k: v["name_en"] for k, v in S.CATEGORIES.items()})
    bad = keep[keep["category_name"].isna()]
    if not bad.empty:
        raise SystemExit(f"unknown category_code on: {bad['channel_name'].tolist()}")
    keep.drop(columns=["url"]).to_excel(S.CHANNEL_MASTER, index=False)
    print(f"{len(keep)} channels -> {S.CHANNEL_MASTER}")
    print(keep.groupby("category_code").size().to_string())


if __name__ == "__main__":
    {"build": build, "finalize": finalize}[sys.argv[1] if len(sys.argv) > 1 else "build"]()
