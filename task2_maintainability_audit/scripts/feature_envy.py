#!/usr/bin/env python3
"""Step 1.2: Feature Envy candidates (Lanza-Marinescu thresholds), AST based.

Usage: python -I feature_envy.py --root <zulip clone>
Output: output/feature_envy.csv

shortcut: only attributes read through a method's own parameters count as foreign
data (no type inference, no locals), so this is a lower bound.
"""
import ast
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "output"
SCOPE = ["zerver", "zproject", "zilencer", "analytics", "confirmation", "corporate"]


def envy(method):
    """(foreign attributes, own attributes, providers) read by one method."""
    args = method.args
    params = {a.arg for a in args.posonlyargs + args.args + args.kwonlyargs}
    params -= {"self", "cls"}
    called = {id(n.func) for n in ast.walk(method) if isinstance(n, ast.Call)}
    foreign, own = set(), set()
    for n in ast.walk(method):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            if n.value.id == "self":
                own.add(n.attr)
            elif n.value.id in params and id(n) not in called:
                foreign.add((n.value.id, n.attr))
    return len(foreign), len(own), Counter(p for p, _ in foreign)


def main():
    sample = ast.parse("def f(self, o):\n return o.a+o.b+o.c+o.d+o.e+o.g+o.run()").body[0]
    assert envy(sample)[:2] == (6, 0)

    root = Path(sys.argv[sys.argv.index("--root") + 1])
    rows = []
    for package in SCOPE:
        for path in sorted((root / package).rglob("*.py")):
            rel = path.relative_to(root).as_posix()
            if {"tests", "migrations"} & set(rel.split("/")) or path.name.startswith("test"):
                continue
            for cls in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if not isinstance(cls, ast.ClassDef):
                    continue
                for m in cls.body:
                    if not isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    if not m.args.args or m.args.args[0].arg != "self":
                        continue
                    atfd, own, providers = envy(m)
                    if atfd > 5 and own / (own + atfd) < 1 / 3 and len(providers) <= 5:
                        rows.append({"file": rel, "class": cls.name, "method": m.name,
                                     "line": m.lineno, "foreign_attrs": atfd,
                                     "own_attrs": own, "envied": providers.most_common(1)[0][0]})
    table = pd.DataFrame(rows).sort_values("foreign_attrs", ascending=False)
    table.to_csv(OUT / "feature_envy.csv", index=False)
    print(f"feature envy candidates: {len(table)}")
    print(table.head(12).to_string(index=False))


if __name__ == "__main__":
    main()
