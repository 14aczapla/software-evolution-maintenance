#!/usr/bin/env python3
"""Charts for the final audit report (matplotlib -> output/charts/*.png)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np

OUT = Path(__file__).resolve().parent.parent / "output"
CH = OUT / "charts"
CH.mkdir(exist_ok=True)

plt.rcParams.update({"figure.dpi": 110, "font.size": 9,
                     "axes.grid": True, "grid.alpha": 0.3})


def short(p: str, n=55):
    return p if len(p) <= n else "…" + p[-(n - 1):]


# ---- 1) hotspot matrix ------------------------------------------------------
# y = the complexity part of the hotspot score (mean of min-max normalised max
# cognitive, summed cognitive and SLOC), so the chart matches the ranking.
hot = pd.read_csv(OUT / "hotspots.csv")
hot["complexity_index"] = (hot["hotspot_score"] / hot["churn_n"]).fillna(0)
top5 = hot.head(5)
rest = hot.iloc[5:]
fig, ax = plt.subplots(figsize=(9, 6))
ax.scatter(rest["n_commits"], rest["complexity_index"],
           s=np.sqrt(rest["sloc"]) * 5, alpha=0.35, c="steelblue",
           label="product files")
ax.scatter(top5["n_commits"], top5["complexity_index"],
           s=np.sqrt(top5["sloc"]) * 5, alpha=0.85, c="crimson",
           edgecolors="black", linewidths=0.6, label="top 5 hotspots")
# iso-lines of the hotspot score: score = churn_n * complexity_index
xs = np.logspace(0, np.log10(hot["n_commits"].max() * 1.3), 200)
lc = np.log1p(hot["n_commits"])
cn = (np.log1p(xs) - lc.min()) / (lc.max() - lc.min())
for level in (0.1, 0.25, 0.5):
    with np.errstate(divide="ignore"):
        ys = np.where(cn > 0, level / cn, np.nan)
    ax.plot(xs, ys, ls="--", lw=0.8, color="grey")
    ax.text(xs[-1], level / cn[-1], f" score {level}", fontsize=7,
            color="grey", va="center")
offsets = [(-150, -4), (-80, 22), (8, 10), (-150, -22), (12, 14)]
for (_, r), off in zip(top5.iterrows(), offsets):
    ax.annotate(f"{short(r['file'], 40)} (#{_ + 1})",
                (r["n_commits"], r["complexity_index"]),
                textcoords="offset points", xytext=off, fontsize=7,
                arrowprops=dict(arrowstyle="-", lw=0.5, color="black"))
ax.set_xscale("log")
ax.set_ylim(0, 1.05)
ax.set_xlabel("Change frequency (commits, last 24 months, log scale)")
ax.set_ylabel("Complexity index (normalised max cog., sum cog., SLOC)")
ax.set_title("Hotspot matrix: complexity vs. change frequency (Zulip, 2024-11→2026-11)")
ax.legend(loc="upper left", fontsize=8)
plt.tight_layout()
plt.savefig(CH / "hotspot_matrix.png")
plt.close()

# ---- 2) smell distribution ---------------------------------------------------
# Design-relevant smells only (product code where the tool allows it), coloured
# by severity; style messages and import-error artefacts are left out.
def is_test(path):
    parts = path.split("/")
    return "tests" in parts or parts[-1] == "tests.py" or parts[-1].startswith("test_")


pyl = pd.read_csv(OUT / "smells_pylint_top.csv").set_index("symbol")["count"]
god = pd.read_csv(OUT / "god_classes.csv")
lng = pd.read_csv(OUT / "long_methods.csv")
fe = pd.read_csv(OUT / "feature_envy.csv")
dead = pd.read_csv(OUT / "dead_code_candidates.csv")
shot = pd.read_csv(OUT / "shotgun_surgery.csv")
smells = [
    ("Duplicated code (pylint)", int(pyl["duplicate-code"]), "medium"),
    ("Cyclic import (pylint)", int(pyl["cyclic-import"]), "high"),
    ("Too many locals (pylint)", int(pyl["too-many-locals"]), "medium"),
    ("Too many arguments (pylint)", int(pyl["too-many-arguments"]), "medium"),
    ("Dead code candidates (vulture)", len(dead), "low"),
    ("Long method, non-test (lizard)", int((~lng.file.map(is_test)).sum()), "high"),
    ("God class, non-test (AST)", int((~god.file.map(is_test)).sum()), "high"),
    ("Feature Envy (AST)", len(fe), "medium"),
    ("Shotgun Surgery candidates (git)", len(shot), "medium"),
]
colors = {"high": "#c0392b", "medium": "#e67e22", "low": "#95a5a6"}
fig, ax = plt.subplots(figsize=(9, 5.5))
ypos = range(len(smells))[::-1]
bars = ax.barh(ypos, [s[1] for s in smells], color=[colors[s[2]] for s in smells])
ax.set_yticks(list(ypos))
ax.set_yticklabels([s[0] for s in smells])
for b, s in zip(bars, smells):
    ax.text(b.get_width() + 8, b.get_y() + b.get_height() / 2, f"{s[1]:,}",
            va="center", fontsize=8)
ax.set_xlim(0, max(s[1] for s in smells) * 1.12)
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color=c, label=f"{k} severity") for k, c in colors.items()],
          loc="lower right", fontsize=8)
ax.set_xlabel("Number of findings")
ax.set_title("Code smell distribution (design smells; style and import-error excluded)")
plt.tight_layout()
plt.savefig(CH / "smell_distribution.png")
plt.close()

# ---- 3) monthly commits -------------------------------------------------------
ma = pd.read_csv(OUT / "monthly_activity.csv")
x = np.arange(len(ma))
fig, ax = plt.subplots(figsize=(9, 4))
ax.bar(x, ma["n_commits"], color="seagreen", width=0.8, label="commits")
ax2 = ax.twinx()
ax2.plot(x, ma["n_authors"], color="crimson", marker=".", lw=1, label="authors")
ax2.set_ylabel("distinct authors", color="crimson")
ax2.grid(False)
ax.set_ylabel("commits (whole repository)")
ax.set_xticks(x)
ax.set_xticklabels(ma["month"], rotation=60, fontsize=7)
ax.set_title("Commit activity per month (first and last month are partial)")
plt.tight_layout()
plt.savefig(CH / "monthly_activity.png")
plt.close()

# ---- 4) hidden co-change pairs -------------------------------------------------
hc = pd.read_csv(OUT / "hidden_couples.csv")
hidden = hc[~hc.get("direct_import", False)] if "direct_import" in hc else hc
hidden = hidden.sort_values("shared_commits", ascending=False).head(10)
if len(hidden):
    labels = [f"{short(a, 26)}\n↔ {short(b, 26)}" for a, b in
              zip(hidden.file_a, hidden.file_b)]
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.barh(range(len(hidden))[::-1], hidden["shared_commits"], color="slateblue")
    ax.set_yticks(range(len(hidden))[::-1])
    ax.set_yticklabels(labels, fontsize=7)
    ax.set_xlabel("shared commits (last 24 months)")
    ax.set_title("Hidden logical coupling: high co-change, no direct import")
    plt.tight_layout()
    plt.savefig(CH / "hidden_couples.png")
    plt.close()

# copy the charts used by the final report
import shutil
FIG = OUT.parent / "final_report" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
for name in ("hotspot_matrix.png", "smell_distribution.png"):
    shutil.copy(CH / name, FIG / name)

print("charts written to", CH)
for f in sorted(CH.glob("*.png")):
    print(" -", f.name)
