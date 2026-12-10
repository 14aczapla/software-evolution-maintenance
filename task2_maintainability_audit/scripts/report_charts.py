#!/usr/bin/env python3
"""Extra charts for the final report, from the committed CSVs in output/.

Writes PNGs to output/charts/ and final_report/figures/:
  ownership_distribution.png   main-author share per file (files with >= 5 commits)
  cochange_heatmap.png         co-change shares in the channel (stream) cluster
Usage: python -I scripts/report_charts.py
"""
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
CH = OUT / "charts"
FIG = ROOT / "final_report" / "figures"
CH.mkdir(exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.dpi": 110, "font.size": 9,
                     "axes.grid": True, "grid.alpha": 0.3})
BLUE, ORANGE, RED = "steelblue", "darkorange", "crimson"


def is_test(path):
    parts = path.split("/")
    return "tests" in parts or parts[-1] == "tests.py" or parts[-1].startswith("test_")


def is_product(path):
    return not is_test(path) and "migrations" not in path.split("/")


def save(fig, name):
    fig.tight_layout()
    fig.savefig(CH / name)
    plt.close(fig)
    shutil.copy(CH / name, FIG / name)
    print(" -", name)


ch = pd.read_csv(OUT / "churn_per_file.csv")

# ---- ownership -------------------------------------------------------------------
ow = pd.read_csv(OUT / "ownership_per_file.csv")
ow = ow.merge(ch[["file", "n_commits"]], on="file")
ow = ow[ow.file.map(is_product) & (ow.n_commits >= 5)]
fig, axes = plt.subplots(1, 2, figsize=(9, 3.4))
axes[0].hist(ow.top_author_pct, bins=np.arange(0, 105, 5), color=BLUE)
axes[0].axvline(80, color=RED, ls="--", lw=1)
axes[0].text(81, axes[0].get_ylim()[1] * 0.85,
             f"bus factor 1\n(>= 80%): {(ow.top_author_pct >= 80).sum()}", color=RED, fontsize=8)
axes[0].set_xlabel("main author's share of commits (%)")
axes[0].set_ylabel("product files")
a = ow.n_authors.clip(upper=15).value_counts().sort_index()
axes[1].bar(a.index, a.values, color=ORANGE)
axes[1].set_xlabel("distinct authors per file (15 = 15 or more)")
axes[1].set_ylabel("product files")
fig.suptitle(f"Code ownership ({len(ow)} product files with at least 5 commits)", fontsize=10)
save(fig, "ownership_distribution.png")

# ---- co-change heatmap: channel cluster ---------------------------------------------
files = ["zerver/lib/types.py", "zerver/lib/subscription_info.py",
         "zerver/models/streams.py", "zerver/actions/streams.py",
         "zerver/lib/streams.py", "zerver/views/streams.py"]
pairs = pd.read_csv(OUT / "cochange_pairs.csv")
pairs = pairs[pairs.file_a.isin(files) & pairs.file_b.isin(files)]
m = pd.DataFrame(np.nan, index=files, columns=files)
for r in pairs.itertuples():
    m.loc[r.file_a, r.file_b] = r.pct_a  # % of row file's commits
    m.loc[r.file_b, r.file_a] = r.pct_b
fig, ax = plt.subplots(figsize=(7.5, 5.2))
im = ax.imshow(m.values, cmap="Oranges", vmin=0, vmax=100)
labels = [f.replace("zerver/", "") for f in files]
ax.set_xticks(range(len(files)))
ax.set_xticklabels(labels, rotation=35, ha="right")
ax.set_yticks(range(len(files)))
ax.set_yticklabels(labels)
ax.grid(False)
for i in range(len(files)):
    for j in range(len(files)):
        v = m.values[i, j]
        if not np.isnan(v):
            ax.text(j, i, f"{v:.0f}%", ha="center", va="center", fontsize=8,
                    color="white" if v > 60 else "black")
fig.colorbar(im, ax=ax, label="% of the row file's commits that also change the column file")
ax.set_title("Temporal coupling in the channel (stream) feature")
save(fig, "cochange_heatmap.png")
