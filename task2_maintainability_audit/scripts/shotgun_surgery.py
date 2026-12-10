#!/usr/bin/env python3
"""Task 1.2: Shotgun Surgery candidates from the committed co-change data.

A product file is a candidate when its changes repeatedly drag along changes
in several other product files in different packages:
  - partner: another product file with >= MIN_SHARED shared commits that
    co-changes in >= MIN_PCT % of this file's commits
  - candidate: >= MIN_PARTNERS partners spread over >= MIN_DIRS directories

Inputs:  output/cochange_pairs.csv, output/churn_per_file.csv
Output:  output/shotgun_surgery.csv
Usage:   python -I scripts/shotgun_surgery.py
"""
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "output"
MIN_SHARED = 5
MIN_PCT = 30.0
MIN_PARTNERS = 3
MIN_DIRS = 2


def is_test(path):
    parts = path.split("/")
    name = parts[-1]
    return "tests" in parts or name == "tests.py" or name.startswith("test_")


def is_product(path):
    return not is_test(path) and "migrations" not in path.split("/")


def main():
    pairs = pd.read_csv(OUT / "cochange_pairs.csv")
    churn = pd.read_csv(OUT / "churn_per_file.csv").set_index("file")["n_commits"]
    pairs = pairs[pairs.file_a.map(is_product) & pairs.file_b.map(is_product)
                  & (pairs.shared_commits >= MIN_SHARED)]
    # one row per (file, partner) direction, with the share of *file*'s commits
    a = pairs.rename(columns={"file_a": "file", "file_b": "partner", "pct_a": "pct"})
    b = pairs.rename(columns={"file_b": "file", "file_a": "partner", "pct_b": "pct"})
    edges = pd.concat([a, b])[["file", "partner", "shared_commits", "pct"]]
    edges = edges[edges.pct >= MIN_PCT]

    rows = []
    for f, g in edges.groupby("file"):
        dirs = g.partner.str.rsplit("/", n=1).str[0].nunique()
        if len(g) < MIN_PARTNERS or dirs < MIN_DIRS:
            continue
        g = g.sort_values("pct", ascending=False)
        rows.append({"file": f, "n_commits": int(churn.get(f, 0)),
                     "partners": len(g), "partner_dirs": dirs,
                     "partner_files": "|".join(
                         f"{p} ({s}, {pc:.0f}%)" for p, s, pc in
                         zip(g.partner, g.shared_commits, g.pct))})
    res = pd.DataFrame(rows).sort_values(["partners", "partner_dirs", "n_commits"],
                                         ascending=False)
    res.to_csv(OUT / "shotgun_surgery.csv", index=False)
    print(f"shotgun_surgery.csv: {len(res)} candidates")
    print(res[["file", "n_commits", "partners", "partner_dirs"]].to_string(index=False))


if __name__ == "__main__":
    main()
