# Maintainability Audit & Refactoring Plan (Zulip, Python)

Audit of `zulip/zulip` (branch `main`, commit `0d59088`, history
`eec9b8e..0d59088` = 2024-11-15 to 2026-11-14) in three stages:

1. **Data collection:** static metrics, code smells, repository-evolution
   metrics, dependency/coupling analysis.
2. **Correlation:** hotspots, logical coupling, knowledge-loss risk.
3. **Root cause analysis:** diagnostic cards and a prioritised roadmap.

Toolchain: lizard, radon, pygount, xenon, mccabe, pylint, ruff, vulture,
git log, Pydeps, Pyreverse, Import-linter.

* **Final report:** `final_report/main.tex` (read this first)
  (LaTeX for Overleaf: zip `final_report/` and use New Project → Upload Project)
* **Stage 1:** `REPORT_STAGE1.md` (data collection)
* **Stage 2:** `REPORT_STAGE2.md` (hotspots, logical coupling, knowledge-loss risk)
* **Stage 3:** `REPORT_STAGE3.md` (diagnostic cards, prioritization)
* **Data:** `output/*.csv` (+ `output/charts/`), tool raw outputs in `output/tools/`
* **Scripts:** `scripts/*.py` (one script per metric group)

## Reproduce (Windows)

```bat
git clone --shallow-since=2024-11-15 https://github.com/zulip/zulip.git zulip
git -C zulip checkout 0d59088
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python scripts\static_metrics.py --root zulip --scope zerver zproject zilencer analytics confirmation corporate
.venv\Scripts\python scripts\evolution_metrics.py --root zulip --prefix zerver/ zproject/ zilencer/ analytics/ confirmation/ corporate/
.venv\Scripts\python scripts\smells_aggregate.py --pylint output\pylint_raw.json --ruff output\ruff_raw.json --vulture output\vulture_raw.txt
.venv\Scripts\python -I scripts\feature_envy.py --root zulip
.venv\Scripts\python -I scripts\shotgun_surgery.py
.venv\Scripts\python -I scripts\hotspots.py --root zulip
.venv\Scripts\python -I scripts\stage3_evidence.py --root zulip
.venv\Scripts\python scripts\charts.py
.venv\Scripts\python -I scripts\report_charts.py
.venv\Scripts\python scripts\toolchain_metrics.py
.venv\Scripts\python scripts\toolchain_graphs.py
```

`smells_aggregate.py` reads the raw pylint (JSON), ruff (JSON) and vulture
(text) outputs, which are committed in `output/`.
`toolchain_metrics.py` runs the recommended metric tools (radon, pygount,
xenon, mccabe — raw outputs in `output/tools/`; `radon hal` is the Halstead
source). `toolchain_graphs.py` runs Pydeps/Pyreverse/Import-linter (§5) and
the PyDriller attempt, and is the slow step (PyDriller re-walks 10k commits).

## Main outputs

| File | Contents |
|---|---|
| `output/files_size.csv` | SLOC/comments/blank per file |
| `output/functions_complexity.csv` | cyclomatic + cognitive per function (lizard) |
| `output/modules_halstead.csv` | Halstead per module (`radon hal`) |
| `output/classes_metrics.csv` | LOC/methods/DIT/CBO per class |
| `output/modules_coupling.csv` | per-module import graph |
| `output/smells_pylint_top.csv`, `smells_ruff_top.csv`, `god_classes.csv`, `long_methods.csv`, `dead_code_candidates.csv` | smell tallies |
| `output/feature_envy.csv` | Feature Envy candidates |
| `output/shotgun_surgery.csv` | Shotgun Surgery candidates (from co-change pairs) |
| `output/churn_per_file.csv`, `author_activity.csv`, `monthly_activity.csv`, `ownership_per_file.csv` | churn and ownership |
| `output/cochange_pairs.csv` | temporal coupling: all 20,450 co-changing file pairs (shared commits, % of each file's commits) |
| `output/hidden_couples.csv` | pairs with >70% shared commits and no import either way (Task 2.2) |
| `output/hotspots.csv`, `bus_factor_risks.csv` | hotspot + bus-factor ranking |
| `output/charts/*.png` | charts (`charts.py`, `report_charts.py`); the report's copies are in `final_report/figures/` |
| `output/tools/*` | raw outputs of the recommended toolchain (radon, pygount, xenon, mccabe, pydeps/pyreverse DOT, import-linter) |

## Known limitations

* Shallow clone: history only since 2024-11-15 (24 months). Its boundary commit is excluded from evolution metrics.
* pylint/ruff ran without Zulip's runtime deps → 4,944 `import-error` pylint
  messages are environment artifacts, not code smells.
* DIT/CBO are computed over the in-repo class graph only (external Django
  bases unresolved).
* Test files are included in metrics but excluded from hotspot ranking.
* `output/cochange_pairs.csv` counts every commit; `hidden_couples.csv`
  additionally ignores commits touching more than 30 files.
* Test coverage is a proxy (Zulip's CI coverage-enforcement list and
  `nocoverage` pragmas); the test suite was not run (it needs PostgreSQL).
* PyDriller (2.12) could not be used for per-file churn — its
  `modified_files` exposes basenames only, not paths (library limitation;
  script fixed for future runs). Evolution metrics come from `git log`.
