"""Compare KII from Python (data/processed/kii_python.csv) with the SQL view vw_kii.

Passes when every channel x profile pair exists in both and differs by
no more than 0.01. Needs sqlcmd on PATH and the KADER database built.

Usage:  python tests/test_reconciliation.py [--server .\\SQLEXPRESS]
"""
from __future__ import annotations

import argparse
import io
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kader import settings as S  # noqa: E402

TOLERANCE = 0.01


def sql_kii(server: str) -> pd.DataFrame:
    query = "SET NOCOUNT ON; SELECT channel_id, profile, kii, [rank] FROM KADER.dbo.vw_kii;"
    out = subprocess.run(["sqlcmd", "-S", server, "-E", "-C", "-b", "-W", "-s", "|", "-Q", query],
                         capture_output=True, text=True, check=True).stdout
    lines = [ln for ln in out.splitlines() if ln.strip() and not set(ln.strip()) <= {"-", "|"}]
    df = pd.read_csv(io.StringIO("\n".join(lines)), sep="|")
    df["kii"] = pd.to_numeric(df["kii"], errors="coerce")
    return df


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default=r".\SQLEXPRESS")
    args = ap.parse_args()
    py = pd.read_csv(S.PROCESSED / "kii_python.csv")
    sq = sql_kii(args.server)
    m = py.merge(sq, on=["channel_id", "profile"], how="outer", suffixes=("_py", "_sql"), indicator=True)
    missing = m[m["_merge"] != "both"]
    m["diff"] = (m["kii_py"] - m["kii_sql"]).abs()
    worst = m["diff"].max()
    rank_mismatch = int((m["_merge"] == "both").sum() - (m["rank_py"] == m["rank_sql"]).sum())
    print(f"pairs: python {len(py)}, sql {len(sq)}, missing on one side {len(missing)}")
    print(f"largest KII difference: {worst:.6f} (tolerance {TOLERANCE})")
    print(f"rank mismatches: {rank_mismatch}")
    ok = missing.empty and worst <= TOLERANCE
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
