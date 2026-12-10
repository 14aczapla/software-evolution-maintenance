# Maintainability audit, Stage 1: Zulip

**Repo:** `zulip/zulip` @ `main`, HEAD `0d59088` (2026-11-14), history since 2024-11-15 (10,690 commits, 24 months).
**Scope:** `zerver zproject zilencer analytics confirmation corporate`, 1,973 Python files.
All results: `output/*.csv` · reproduction: `README.md`.

## 1. Method

| Metric | Tool |
|---|---|
| SLOC, import graph | Python `tokenize`/`ast` (stdlib) |
| Cyclomatic + cognitive complexity | lizard 1.26 (per function) |
| Halstead (h1, h2, N1, N2, volume, effort, difficulty) | radon hal (per module) |
| Smells | pylint 4, ruff, vulture |
| Churn, ownership, co-change | git log CLI (10,690 commits; shallow boundary commit excluded, `.mailmap` applied, renames not followed) |
| Feature Envy | Python `ast` script (`scripts/feature_envy.py`), because none of the listed tools detects it |
| DIT, CBO | Python `ast` script; the listed tools do not report class-level metrics (see below) |
| Dependency & coupling analysis (§5) | pydeps, pyreverse, import-linter |

*Pydeps works on module imports, Pyreverse draws UML class diagrams and
Import-linter checks layering contracts. None of them reports class-level DIT
or CBO, so a small AST script computes both over the in-repo class graph. The
three tools are used for dependency analysis in §5.*

Thresholds: *god class* = class LOC ≥ 400 and methods ≥ 12 · *long method* = LOC ≥ 80 or cognitive ≥ 40 · *feature envy* = method reading >5 attributes of its parameters, with under 1/3 of accessed attributes on `self`, from ≤5 providers · *co-change pair* = >70% shared commits in both directions, ≥5 shared.

## 2. Task 1.1: static metrics

329,889 SLOC · 13,384 functions · 2,920 classes. Complexity is healthy at the median (cyclomatic 1 / cognitive 0) but has a long tail (max 368 / 955). Top-5 functions by cognitive complexity:

| File | Function | LOC | CCN | Cognitive |
|---|---|---|---|---|
| `zerver/lib/events.py` | `apply_event` | 857 | 368 | 955 |
| `zerver/views/registration.py` | `registration_helper` | 480 | 82 | 181 |
| `zerver/lib/events.py` | `fetch_initial_state_data` | 557 | 124 | 172 |
| `zerver/lib/import_realm.py` | `do_import_realm` | 593 | 81 | 107 |
| `zerver/views/realm.py` | `update_realm` | 402 | 82 | 107 |

* Halstead (`radon hal`): product mean effort 1,569; highest `corporate/lib/stripe.py` (478,271, difficulty 17.5), `zerver/lib/markdown/__init__.py` (133,013), `zerver/lib/events.py` (123,353). These are also the largest and most complex files.
* DIT: max depth 5 (mostly Django test-case hierarchies); 229 classes at DIT ≥ 3.
* CBO: highest for `S3Destination`/`LocalDestination` (55) in `import_realm.py`, because the import/export code touches nearly every model.
* Largest product class: `BillingSession` (`stripe.py`, 3,603 LOC, 102 methods).

## 3. Task 1.2: smells

pylint 33,834 messages · ruff 2,170 · vulture 255 dead-code candidates.

| Smell (pylint) | Count | Note |
|---|---|---|
| missing-docstring (3×) | 14,829 | style |
| import-error | 4,944 | analysis-venv artifact, not code |
| duplicate-code | 783 | mostly webhooks and fixtures |
| cyclic-import | 524 | weak module boundaries |
| too-many-locals / -arguments | 426 / 327 | design |

Structural: 104 god classes (only 9 in product code, e.g. `BillingSession`, `Realm`, `UserProfile`; the rest are test classes), 448 long methods (156 in product code), 783 duplicate-code messages, 524 cyclic imports, 255 dead-code candidates, 8 Feature Envy candidates. Ruff agrees (C901: 228, too-many-statements: 267).

### Smells by severity

Severity is our judgement of the effect on change cost, not a tool output.

| Severity | Smell | Count | Why |
|---|---|---|---|
| High | Cyclic import | 524 | blocks isolated change and testing |
| High | God class (product) | 9 | many reasons to change one class |
| High | Long method (product) | 156 | hard to understand and test |
| Medium | Duplicated code | 783 | fixes must be repeated |
| Medium | Too many locals / arguments | 426 / 327 | symptom of long methods |
| Medium | Feature Envy | 8 | behaviour sits away from its data |
| Medium | Shotgun Surgery (candidates) | 7 files | changes drag along 3–6 other product files in 2–4 packages (`output/shotgun_surgery.csv`) |
| Low | Dead code (candidates) | 255 | unverified; Django uses dynamic references |
| Low | Missing docstring | 14,829 | style |
| Excluded | `import-error` | 4,944 | analysis environment artifact |

Feature Envy (`output/feature_envy.csv`): 6 of 8 candidates are `BillingSession` methods working mostly on a `plan` object, e.g. `get_billing_context_from_plan` (18 foreign, 7 own attributes). The other two (a log formatter and a middleware) are expected by their role. Only attributes read through parameters are counted, so this is a lower bound.

## 4. Task 1.3: evolution (24 months)

10,690 commits (3,069 touch in-scope Python) · 246 contributors · 1,046 in-scope files with churn. Top churn in product code: `integrations.py` (134), `event_types.py` (115), `streams.py` lib (115), `stripe.py` (113), `views/streams.py` (101), `events.py` (97). Top contributor: Aman Agrawal (1,073).

* Ownership: 184 of 512 changed product files had exactly one author; `events.py` has 25 authors.
* Temporal coupling: 20,450 co-changed pairs; 6 pairs share >70% in both directions with ≥5 shared commits. Most shared commits among all pairs: `lib/streams.py` ↔ `tests/test_subs.py` (54). Strongest lockstep without an import: `upload/local.py` ↔ `upload/s3.py` (19 shared, 90.5% / 76.0%).
* Hotspots (complexity × churn) are analysed in `REPORT_STAGE2.md`.

## 5. Dependency and coupling analysis (Pydeps, Pyreverse, Import-linter)

* Pydeps: the import graph of the six scopes merges into one `zerver` core
  (766 views + 1,143 actions). `zilencer`, `confirmation` and `corporate` are
  separate components (DOT: `output/tools/pydeps_zerver.dot`).
* Pyreverse: UML class diagrams (DOT: `output/tools/pyreverse_*.dot`) show the
  same coupled core at class level.
* Import-linter: all 3 forbidden layering contracts are broken, by 105 import
  chains:

| Contract | Illegal chains |
|---|---|
| `zerver.lib` → `zerver.actions` | 54 |
| `zerver.views.webhooks` → `zerver.views` | 33 |
| `zerver.models` → `zerver.views` | 6 |

  `zilencer` / `confirmation` / `corporate` stay independent (0 cross-imports).

Layers are crossed throughout the core, for example `zerver.lib` importing
`zerver.actions`. This is the same coupled `lib ↔ actions` core that Pydeps
shows and that pylint's 524 cyclic-import messages point to (§3).

## 6. Conclusions

1. `apply_event` in `events.py` is the most complex function (cognitive 955, CCN 368) in a file changed in 97 commits. Common limits for cognitive complexity are around 15.
2. Architecture: `zerver/` is one coupled block; layering is violated (Import-linter) and 524 cyclic imports confirm it. Refactoring candidates: the `lib ↔ actions` boundary, and webhook views that embed full message parsers.
3. Size and complexity: medians are healthy; risk is concentrated in a short tail (top-10 functions, 9 product god classes).
4. Change history: the event and stream subsystems change often together with their tests; the channel (stream) feature is the main Shotgun Surgery cluster (`types.py`, `subscription_info.py`, `models/streams.py`, `actions/streams.py` change together with `lib/streams.py` and `views/streams.py`), and `local.py`/`s3.py` change in lockstep; ownership risk is analysed in `REPORT_STAGE2.md`.

*Limitations: shallow clone (24 months); pylint without Zulip's runtime deps (import-error artifact); DIT/CBO ignore external Django bases; PyDriller run (2.12) could not be used for per-file churn because its `modified_files` exposes basenames only, not paths (a library limitation; the script is fixed for future runs). Evolution metrics come from `git log`.*
