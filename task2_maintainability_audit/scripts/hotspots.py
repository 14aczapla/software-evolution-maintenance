#!/usr/bin/env python3
"""Stage 2: hotspots, hidden logical coupling, knowledge-loss (bus factor) risk.

Usage: python -I hotspots.py --root <zulip clone checked out at the audited commit>
Inputs: git history of the clone, output/functions_complexity.csv, output/files_size.csv
Outputs: output/hotspots.csv, output/hidden_couples.csv, output/bus_factor_risks.csv
"""
import ast
import subprocess
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "output"
SCOPE = ("zerver/", "zproject/", "zilencer/", "analytics/", "confirmation/", "corporate/")
SINCE = "2024-11-15"
BULK = 30  # commits touching more files are sweeps, ignored for co-change only
MIN_SHARED = 5
INACTIVE_BEFORE = "2026-05-14"  # 6 months before the audited commit


def is_test(path):
    parts = path.split("/")
    name = parts[-1]
    return "tests" in parts or name == "tests.py" or name.startswith("test_")


def is_product(path):
    return not is_test(path) and "migrations" not in path.split("/")


def imported_modules(path, source):
    """Dotted names a file imports; `from a import b` yields both a and a.b."""
    package = path.split("/")[:-1]
    found = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join(base + ([node.module] if node.module else []))
            found.add(module)
            found.update(f"{module}.{a.name}" for a in node.names)
    return found


def dotted(path):
    return path.removesuffix(".py").removesuffix("/__init__").replace("/", ".")


def read_history(root):
    cmd = ["git", "-C", str(root), "log", f"--since={SINCE}", "--no-renames",
           "--name-only", "--date=short", "--format=%x01%H|%aN|%cd"]
    text = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout
    # A shallow clone's boundary commits "add" every file; they are not real changes.
    shallow = root / ".git" / "shallow"
    boundary = set(shallow.read_text().split()) if shallow.is_file() else set()
    commits, last_active, skipped = [], {}, []
    for block in text.split("\x01")[1:]:
        head, *lines = block.splitlines()
        sha, rest = head.split("|", 1)
        author, date = rest.rsplit("|", 1)
        files = {f for f in lines if f.startswith(SCOPE) and f.endswith(".py")}
        if sha in boundary:
            skipped.append(len(files))
            continue
        last_active[author] = max(date, last_active.get(author, date))
        commits.append((author, files))
    print(f"commits: {len(commits)}; boundary commits skipped: {len(skipped)} "
          f"touching {sum(skipped)} files")
    return commits, last_active


def main():
    assert imported_modules("a/b/c.py", "from a import d\nfrom . import e") >= {"a.d", "a.b.e"}
    assert is_test("zerver/webhooks/x/tests.py") and not is_test("zerver/lib/events.py")

    root = Path(sys.argv[sys.argv.index("--root") + 1])
    commits, last_active = read_history(root)

    churn, authors, pairs, coupling_churn = Counter(), defaultdict(Counter), Counter(), Counter()
    for author, files in commits:
        for f in files:
            churn[f] += 1
            authors[f][author] += 1
        if len(files) <= BULK:
            coupling_churn.update(files)
            pairs.update(combinations(sorted(files), 2))

    fn = pd.read_csv(OUT / "functions_complexity.csv")
    cog = fn.groupby("file").cognitive.agg(
        max_cognitive="max", avg_cognitive="mean", sum_cognitive="sum",
        n_functions="count").reset_index()
    files = pd.read_csv(OUT / "files_size.csv").merge(cog, on="file", how="left").fillna(0)
    files["n_commits"] = files.file.map(churn).fillna(0).astype(int)
    files = files[files.file.map(is_product)].copy()

    # ---- 2.1 hotspots: log churn x complexity, three complexity measures -------
    def norm(s):
        return (s - s.min()) / (s.max() - s.min())

    files["churn_n"] = norm(np.log1p(files.n_commits))
    measures = {"score_max_cog": "max_cognitive", "score_sum_cog": "sum_cognitive",
                "score_sloc": "sloc"}
    for score, column in measures.items():
        files[score] = files.churn_n * norm(files[column])
    files["hotspot_score"] = files[list(measures)].mean(axis=1)
    files = files.sort_values("hotspot_score", ascending=False)
    files.to_csv(OUT / "hotspots.csv", index=False)
    show = ["file", "sloc", "n_commits", "max_cognitive", "sum_cognitive", *measures, "hotspot_score"]
    print(files[show].head(10).to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    for score in measures:
        print(score, "top 5:", files.nlargest(5, score).file.tolist())

    # ---- 2.2 co-change without a direct import ---------------------------------
    imports = {}

    def imports_of(path):
        if path not in imports:
            imports[path] = imported_modules(path, (root / path).read_text(encoding="utf-8"))
        return imports[path]

    rows = []
    for (a, b), n in pairs.items():
        pa, pb = 100 * n / coupling_churn[a], 100 * n / coupling_churn[b]
        if n < MIN_SHARED or min(pa, pb) <= 50:
            continue
        if not (root / a).is_file() or not (root / b).is_file():
            continue
        linked = dotted(b) in imports_of(a) or dotted(a) in imports_of(b)
        common = sorted(m for m in imports_of(a) & imports_of(b)
                        if m.startswith(("zerver.", "zproject.", "corporate.", "zilencer."))
                        and (root / (m.replace(".", "/") + ".py")).is_file())
        rows.append({"file_a": a, "file_b": b, "shared_commits": n,
                     "pct_a": round(pa, 1), "pct_b": round(pb, 1),
                     "direct_import": linked, "test_pair": is_test(a) or is_test(b),
                     "common_imports": "|".join(common)})
    cc = pd.DataFrame(rows).sort_values("shared_commits", ascending=False)
    strong = cc[(cc.pct_a > 70) & (cc.pct_b > 70)]
    hidden = strong[~strong.direct_import]
    hidden.to_csv(OUT / "hidden_couples.csv", index=False)
    print(f"\n>70% both ways: {len(strong)}; no direct import: {len(hidden)}; "
          f"of those test pairs: {hidden.test_pair.sum()}")
    columns = ["file_a", "file_b", "shared_commits", "pct_a", "pct_b"]
    print(hidden[~hidden.test_pair][columns].to_string(index=False))
    print("\nnear threshold (50-70%), product, no import:")
    near = cc[~cc.direct_import & ~cc.test_pair & ~cc.index.isin(strong.index)]
    print(near[columns].head(15).to_string(index=False))
    print("\ntop pairs by shared commits, any link:")
    print(cc[~cc.test_pair][[*columns, "direct_import"]].head(8).to_string(index=False))

    # ---- 2.3 knowledge-loss risk -----------------------------------------------
    core = files[files.sum_cognitive >= files.sum_cognitive.quantile(0.90)].copy()
    core["n_authors"] = [len(authors[f]) for f in core.file]
    top = [authors[f].most_common(1)[0] if authors[f] else ("", 0) for f in core.file]
    core["top_author"] = [name for name, _ in top]
    core["top_author_pct"] = [round(100 * n / c, 1) if c else 0
                              for (_, n), c in zip(top, core.n_commits)]
    core["top_author_last_active"] = core.top_author.map(last_active)
    core["inactive"] = core.top_author_last_active < INACTIVE_BEFORE
    core["bus_factor_1"] = (core.n_authors == 1) | (core.top_author_pct >= 80)
    keep = ["file", "sloc", "n_commits", "max_cognitive", "sum_cognitive", "n_authors",
            "top_author", "top_author_pct", "top_author_last_active", "inactive", "bus_factor_1"]
    risk = core[(core.top_author_pct >= 50) | (core.n_commits == 0)]
    risk = risk[keep].sort_values(["bus_factor_1", "sum_cognitive"], ascending=False)
    risk.to_csv(OUT / "bus_factor_risks.csv", index=False)
    print(f"\ncore files: {len(core)}; bus factor 1: {core.bus_factor_1.sum()}; "
          f"top share >=50%: {(core.top_author_pct >= 50).sum()}; "
          f"untouched: {(core.n_commits == 0).sum()}; inactive top author: {core.inactive.sum()}")
    print(risk.drop(columns="inactive").to_string(index=False))
    print("\ncore files with inactive top author:")
    print(core[core.inactive][keep[:-2]].to_string(index=False))
    stale = sorted(((a, d) for a, d in last_active.items() if d < INACTIVE_BEFORE),
                   key=lambda x: -sum(c[x[0]] for c in authors.values()))[:5]
    for name, date in stale:
        owned = [f for f in files.file if authors[f] and authors[f].most_common(1)[0][0] == name
                 and authors[f][name] / churn[f] >= 0.8]
        print("inactive", name, date, "product files >=80%:", len(owned), owned[:6])


if __name__ == "__main__":
    main()
