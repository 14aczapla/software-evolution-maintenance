#!/usr/bin/env python3
"""Stage 3: test-coverage status, test volume, fix ratio and recent churn per hotspot.

Usage: python -I stage3_evidence.py --root <zulip clone at the audited commit>
Output: output/stage3_evidence.csv
"""
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir
from hotspots import OUT, SINCE, is_test  # noqa: E402

HOTSPOTS = {
    "zerver/lib/events.py": "zerver/tests/test_events.py",
    "corporate/lib/stripe.py": "corporate/tests/test_stripe.py",
    "zproject/backends.py": "zerver/tests/test_auth_backends.py",
    "zerver/lib/import_realm.py": "zerver/tests/test_import_export.py",
    "zerver/views/registration.py": "zerver/tests/test_signup.py",
}
RECENT = "2026-05-14"  # last 6 months before the audited commit
FIX = re.compile(r"\b(fix(e[sd])?|bug|regression|crash)", re.IGNORECASE)


def history(root, path):
    """(sha, subject, date) for each non-boundary commit touching path."""
    shallow = root / ".git" / "shallow"
    boundary = set(shallow.read_text().split()) if shallow.is_file() else set()
    out = subprocess.run(
        ["git", "-C", str(root), "log", f"--since={SINCE}", "--date=short", "--format=%x01%H|%cd|%s", "--", path],
        capture_output=True, text=True, encoding="utf-8", check=True).stdout
    commits = []
    for block in out.split("\x01")[1:]:
        sha, date, subject = block.strip().split("|", 2)
        if sha not in boundary:
            commits.append((sha, subject, date))
    return commits


def full_files(root, path):
    """All files a commit touched (git log -- path lists only path)."""
    return subprocess.run(["git", "-C", str(root), "show", "--name-only", "--format=", path],
                          capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout.split()


def main():
    assert FIX.search("events: Fix crash on reload") and FIX.search("Fixes #12")
    assert not FIX.search("prefix handling") and not FIX.search("debugging aid")

    root = Path(sys.argv[sys.argv.index("--root") + 1])
    backend = (root / "tools" / "test-backend").read_text(encoding="utf-8")
    exempt = backend[backend.index("not_yet_fully_covered"):backend.index("enforce_fully_covered")]
    rows = []
    for path, test_file in HOTSPOTS.items():
        commits = history(root, path)
        with_tests = sum(any(is_test(f) for f in full_files(root, sha)) for sha, _, _ in commits)
        test_src = (root / test_file).read_text(encoding="utf-8")
        rows.append({
            "file": path,
            "enforced_full_coverage": f'"{path}"' not in exempt,
            "nocoverage_pragmas": (root / path).read_text(encoding="utf-8").count("nocoverage"),
            "main_test_file": test_file,
            "test_file_loc": test_src.count("\n"),
            "test_functions": len(re.findall(r"^\s+def test_", test_src, re.M)),
            "commits": len(commits),
            "commits_with_tests": with_tests,
            "fix_commits": sum(bool(FIX.search(s)) for _, s, _ in commits),
            "recent_commits": sum(d >= RECENT for _, _, d in commits),
        })
    table = pd.DataFrame(rows)
    table["fix_ratio"] = (table.fix_commits / table.commits).round(2)
    table["test_cochange_ratio"] = (table.commits_with_tests / table.commits).round(2)
    table.to_csv(OUT / "stage3_evidence.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
