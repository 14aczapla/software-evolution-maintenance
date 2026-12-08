# Maintainability Audit — Stage 2: Zulip

**Repo:** `zulip/zulip` at `0d59088` (2026-11-14), history since 2024-11-15.
**Script:** `scripts/hotspots.py --root <clone>` · **Data:** `output/hotspots.csv`, `hidden_couples.csv`, `bus_factor_risks.csv`.

## 1. Method

- **Product code** excludes tests and migrations.
- **History:** 10,690 commits. The shallow clone's boundary commit is excluded: it appears to add 1,675 in-scope files at once.
- **Authors** are normalised with the repository's `.mailmap`. Renames are not followed.
- **Complexity** comes from Stage 1 (`functions_complexity.csv`, `files_size.csv`).

## 2. Task 2.1 — Hotspots

Each score is min-max(log commits) × min-max(complexity). Three complexity measures are used, because each alone is biased: maximum cognitive complexity favours one huge function, while summed cognitive complexity and SLOC favour large files. The ranking uses the mean of the three scores.

| Rank | File | SLOC | Commits | Max cog. | Sum cog. | max / sum / SLOC scores | Mean |
|---|---|---|---|---|---|---|---|
| 1 | `zerver/lib/events.py` | 1,810 | 97 | 955 | 1,161 | 0.93 / 0.93 / 0.34 | **0.74** |
| 2 | `corporate/lib/stripe.py` | 4,931 | 113 | 50 | 858 | 0.05 / 0.71 / 0.97 | **0.58** |
| 3 | `zproject/backends.py` | 3,278 | 62 | 40 | 547 | 0.04 / 0.40 / 0.56 | **0.33** |
| 4 | `zerver/lib/import_realm.py` | 2,031 | 69 | 107 | 416 | 0.10 / 0.31 / 0.36 | **0.25** |
| 5 | `zerver/views/registration.py` | 1,633 | 76 | 181 | 363 | 0.17 / 0.28 / 0.29 | **0.25** |

![Hotspot matrix](output/charts/hotspot_matrix.png)

*The chart plots maximum cognitive complexity only; labelled points are the top 5 by mean score.*

**How stable is this?**
- Ranks 1 and 2 are clear.
- Ranks 4 and 5 are close to `export.py` (0.24), `markdown/__init__.py` (0.23) and `message_send.py` (0.22).
- With maximum cognitive complexity alone, the top 5 is `events.py`, `registration.py`, `import_realm.py`, `message_send.py`, `views/realm.py`. These files hold the five most complex functions in the Stage 1 table (§2 of `REPORT_STAGE1.md`), apart from `message_send.py`.

### Smells in the top 5

| File | Longest / most complex function (LOC, CCN, cognitive) | Other smells |
|---|---|---|
| `events.py` | `apply_event` (857, 368, 955); `fetch_initial_state_data` (557, 124, 172) | 3 long methods; 11 too-many-nested-blocks |
| `stripe.py` | `do_update_plan` (159, 27, 48) | God class `BillingSession` (3,603 LOC, 102 methods, CBO 44); 9 long methods; 6 Feature Envy; 99 `nocoverage` pragmas |
| `backends.py` | `social_associate_user_helper` (108, 23, 40) | 41 classes in one module; god class `SAMLAuthBackend` (500 LOC); 26 unused arguments |
| `import_realm.py` | `do_import_realm` (593, 81, 107) | 3 long methods; CBO 55 for its `S3Destination`/`LocalDestination` |
| `registration.py` | `registration_helper` (480, 82, 181) | 6 long methods; 11 parameters; 4 too-many-return-statements |

### Root causes

Based on sampled code, structural counts and recent commit subjects, not a full read.

| File | Root cause |
|---|---|
| `events.py` | `apply_event` is one `if/elif` dispatcher over every event type, mutating an untyped `state` dict. `fetch_initial_state_data` builds the same state separately, so each new data field changes both. |
| `stripe.py` | `BillingSession` (102 methods) is a God class: Stripe calls, plan lifecycle, license ledger, invoicing, page context and support actions. The base class also checks for its own subclasses with `isinstance`. |
| `backends.py` | One module holds 40 classes for unrelated authentication methods (email, LDAP, social, SAML, OpenID Connect, remote user), so a change to any of them lands here. |
| `import_realm.py` | A long order-dependent pipeline passes a mutable `data` dict and module-level ID maps between steps. |
| `registration.py` | `registration_helper` mixes realm creation, signup, invites, Slack import, LDAP and license checks, separated by flags and nullable variables. |

**Shared cause:** new features are added by extending a central module or function.

## 3. Task 2.2 — Logical coupling

Criteria: more than 70% shared commits **in both directions**, at least 5 shared commits, and no import in either direction. Commits touching more than 30 files are ignored here. Imports are read from the AST of both files.

Seven pairs exceed 70%; three have a direct import. The remaining four:

| Pair | Shared | Share A / B | Interpretation |
|---|---|---|---|
| `upload/local.py` ↔ `upload/s3.py` | 19 | 90.5% / 76.0% | **The one production-code couple.** |
| `webhooks/gitlab/view.py` ↔ `gitlab/tests.py` | 18 | 72% / 72% | Expected: code and its tests. |
| `checks.py` ↔ `tests/test_checks.py` | 14 | 93.3% / 100% | Expected: code and its tests. |
| `webhooks/jira/view.py` ↔ `jira/tests.py` | 7 | 77.8% / 77.8% | Expected: code and its tests. |

**`local.py` ↔ `s3.py`:** neither imports the other, but both subclass `ZulipUploadBackend` from `upload/base.py`. The dependency is therefore indirect: they are two implementations of one interface, and an interface change must be made in both. `base.py` co-changes with each of them in over 80% of commits. This is parallel change by design more than a hidden defect. pylint's duplicate-code check reports no clone between the two files, so there is no copied code to move into the base class.

**Below the threshold, worth watching:** `tornado/django_api.py` ↔ `tornado/views.py` (7 shared, 58% / 70%) communicate over HTTP (`/api/v1/events/internal`), a contract that imports cannot show.

**Limits:** only `.py` files are analysed, so coupling to JavaScript or `zulip.yaml` is not covered. Calls made through dependency injection or string references are not detected.

## 4. Task 2.3 — Knowledge-loss risk

- **Core file:** top 10% of product files by summed cognitive complexity (76 files).
- **Bus factor 1:** one author, or one author with at least 80% of the file's commits.
- **Inactive:** no commit anywhere in the repository since 2026-05-14 (6 months before the audited commit).

### Bus factor 1

| File | Top author (share) | Commits | Last active | Risk |
|---|---|---|---|---|
| `lib/markdown/api_arguments_table_generator.py` | Sachin Kumar (100%) | 1 | 2026-04-26, **inactive** | Single author has left; documentation tooling, rarely changed. |
| `data_import/microsoft_teams.py` | PieterCK (80%) | 25 | 2026-10-21 | Active owner; knowledge concentrated. |
| `webhooks/gong/view.py` | Sathwik Shetty (83%) | 6 | 2026-08-06 | Isolated integration. |

**Finding:** no frequently changed core component is both bus factor 1 and abandoned. The only file matching both conditions has a single commit in the window.

### Concentration watch list (top author 50–80%, all active)

| Area | Files | Owner (share) |
|---|---|---|
| Data import | `slack.py`, `mattermost.py`, `import_util.py`, `slack_message_conversion.py` | PieterCK (52–75%) |
| Billing | `corporate/lib/stripe.py`, `support.py`, `views/support.py` | Lauryn Menard (52–67%) |
| Authentication | `zproject/backends.py`, `lib/scim.py` | Mateusz Mandera (50–52%) |

The largest exposure is data import: one person leads four of these files plus `microsoft_teams.py`. `stripe.py` and `backends.py` are also hotspots #2 and #3.

**Limits:** ownership is measured by commit count over about two years, not by surviving lines. Older authorship is invisible. "Inactive" means no commits, not that the person is unavailable.

## 5. Conclusions

1. Address `events.py` first: highest score by a wide margin.
2. `stripe.py` and `backends.py` combine size, churn and concentrated ownership.
3. Logical coupling without imports is rare in production code: one pair at the 70% threshold.
4. Knowledge loss is not an immediate threat; data import, billing and authentication need a second maintainer.

## 6. Relation to Stage 1

Both stages exclude the shallow clone's boundary commit, apply `.mailmap` and do not follow renames. Stage 2 additionally ignores commits touching more than 30 files for co-change, and requires no direct import.
