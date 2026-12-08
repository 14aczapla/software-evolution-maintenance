# Maintainability Audit — Stage 3: Zulip

**Repo:** `zulip/zulip` at `0d59088` (2026-11-14), history since 2024-11-15.
**Script:** `scripts/stage3_evidence.py --root <clone>` · **Data:** `output/stage3_evidence.csv`, plus the Stage 1–2 CSVs.

The five issues are the Stage 2 hotspots.

## 1. Evidence added in this stage

| File | Full coverage enforced | `nocoverage` pragmas | Main test file (tests) | Commits | With test change | Fix commits | Last 6 months |
|---|---|---|---|---|---|---|---|
| `events.py` | yes | 3 | `test_events.py` (159) | 97 | 82 (85%) | 4 (4%) | 8 |
| `stripe.py` | yes | 99 | `corporate/tests/test_stripe.py` (73) | 113 | 62 (55%) | 20 (18%) | 16 |
| `backends.py` | yes | 13 | `test_auth_backends.py` (338) | 62 | 40 (65%) | 8 (13%) | 11 |
| `import_realm.py` | **no** | 0 | `test_import_export.py` (43) | 69 | 44 (64%) | 8 (12%) | 11 |
| `registration.py` | yes | 3 | `test_signup.py` (157) | 76 | 47 (62%) | 8 (11%) | 19 |

- **Full coverage enforced.** Zulip's `tools/test-backend` fails CI if any backend file loses 100% line coverage, unless the file is on its `not_yet_fully_covered` list. `import_realm.py` is on that list.
- **`nocoverage` pragmas** exclude lines from that check, so many pragmas mean less real coverage.
- **Fix commits** have a subject matching `fix`, `bug`, `regression` or `crash`. This is a heuristic for how often changes go wrong.
- **Limit:** coverage was not measured by running the tests. The suite needs PostgreSQL and Zulip's provisioning, which this Windows setup lacks. Line coverage also says nothing about how well branches are tested.

## 2. Task 3.1 and 3.2 — Diagnostic cards

### Issue 1: `zerver/lib/events.py` — one dispatcher for every event

**Symptoms**
- `apply_event`: 857 LOC, CCN 368, cognitive 955, 11 parameters. That is about 60 times the common cognitive limit of 15.
- `fetch_initial_state_data`: 557 LOC, CCN 124, cognitive 172, 19 parameters.
- File: 1,810 SLOC, 97 commits, 25 authors, hotspot score 0.74 (rank 1).
- 3 long methods and 11 too-many-nested-blocks messages.

**Root causes**
- **Open/Closed violation.** `apply_event` is an `if/elif` chain over about 48 event types, then over each `op`. Every new feature adds a branch here.
- **Duplicated knowledge.** `fetch_initial_state_data` builds the same state separately. Its docstring asks developers to change both, plus tests, for each new field.
- **Untyped state.** Each branch mutates a `dict[str, Any]`, so nothing checks that a branch matches the initial state.
- **Process.** Features are owned by many teams (25 authors), and each adds its branch to the shared file.

**Refactoring**
- **Replace Conditional with Polymorphism:** a registry mapping event type to a handler function, one module per domain (messages, streams, users…). `apply_event` becomes a lookup.
- **Move Method:** place each domain's initial-state fetch next to its event handler, so one feature lives in one place.
- **Introduce Parameter Object:** group the client capability flags (`client_gravatar`, `slim_presence`, …) into one object.
- Migrate branch by branch: the old chain can call the registry for moved types.

**Risk: low.** Coverage is enforced, 85% of commits also change tests, and `test_events.py` checks each event against its schema. The change is large but mechanical.

### Issue 2: `corporate/lib/stripe.py` — God class `BillingSession`

**Symptoms**
- File: 4,931 SLOC, 113 commits (highest of the five), hotspot rank 2, Halstead effort 478,271 (highest in the product).
- `BillingSession`: 3,603 LOC, 102 methods, CBO 44.
- 6 of the 8 Feature Envy candidates, e.g. `get_billing_context_from_plan` reads 18 attributes of `plan` and 7 of its own.
- 9 long methods (`do_update_plan` 159 LOC, `invoice_plan` cognitive 50); 26 key-smell messages.
- 18% fix commits, the highest of the five.

**Root causes**
- **Single Responsibility violation.** One class handles Stripe API calls, plan lifecycle, license ledger, invoicing, page context, sponsorship and support actions.
- **Inheritance used for the wrong axis.** Subclasses only vary the customer type (realm, remote realm, remote server). Every other responsibility accumulates in the base class.
- **Leaking abstraction.** The base class checks `isinstance(self, RemoteRealmBillingSession)`.
- **Logic away from its data.** Plan calculations live in the session instead of on `CustomerPlan`.

**Refactoring**
- **Extract Class:** `InvoiceService`, `PlanLifecycle`, `LicenseLedgerService`, `SupportActions`, each receiving the session for the customer-specific parts (composition over inheritance).
- **Move Method:** the 6 Feature Envy methods move to `CustomerPlan` or a plan helper.
- **Replace Type Check with Polymorphism:** remove the `isinstance` checks via an overridable method.

**Risk: medium-high.** Coverage is enforced, but 99 pragmas exclude lines from it, and only 55% of commits change tests. Billing errors cost money. One person made 54% of the commits. Extract one service at a time, each in its own release.

### Issue 3: `zerver/views/registration.py` — many flows in one function

**Symptoms**
- `registration_helper`: 480 LOC, CCN 82, cognitive 181 (second-highest in the product), 11 parameters.
- File: 1,633 SLOC, 76 commits, 19 in the last 6 months (most recent activity of the five), 6 long methods.

**Root causes**
- **Single Responsibility violation.** One view serves realm creation, user signup, invite signup, Slack import (start, cancel, poll), LDAP lookup and license checks.
- **Flag-driven control flow.** Flows are told apart by `realm_creation`, nullable `prereg_realm` / `prereg_user` and `password_required`. Import state lives in an untyped `data_import_metadata` dict.
- **Process.** The Slack import feature grew inside this view; most recent commits are its fixes.

**Refactoring**
- **Extract Method / Extract Class per flow:** `RealmCreationFlow`, `UserSignupFlow`, `SlackImportFlow`, chosen once at the top of the view.
- **Replace Primitive with Object:** a typed `ImportMetadata` dataclass replacing `data_import_metadata`.

**Risk: low-medium.** Coverage is enforced and `test_signup.py` has 157 tests. Sign-up is security-relevant, so keep behaviour identical and review each step.

### Issue 4: `zproject/backends.py` — every authentication method in one module

**Symptoms**
- 3,278 SLOC, 41 classes, 181 functions, 62 commits, hotspot rank 3.
- God class `SAMLAuthBackend` (500 LOC); `social_associate_user_helper` 108 LOC, cognitive 40.
- 26 unused-argument messages (backend method signatures dictated by libraries).
- 13% fix commits; one person made 52% of the commits.

**Root causes**
- **Low cohesion at module level.** Email, LDAP, social OAuth, SAML, OpenID Connect and remote-user backends are unrelated but share one file, so any authentication change touches it.
- Individual functions are moderately complex. The problem is the module's size and mixed purpose more than its logic.

**Refactoring**
- **Split Module (Move Class):** a `zproject/backends/` package with one module per family and a shared `base.py` for `ZulipAuthMixin` and helpers. Re-export names from `backends/__init__.py` so settings strings keep working.
- **Extract Class** for SAML request/response handling out of `SAMLAuthBackend`.

**Risk: low.** Moving classes keeps behaviour, coverage is enforced and `test_auth_backends.py` has 338 tests. Django settings refer to backends by import path, so the re-exports must stay.

### Issue 5: `zerver/lib/import_realm.py` — order-dependent import pipeline

**Symptoms**
- `do_import_realm`: 593 LOC, CCN 81, cognitive 107.
- File: 2,031 SLOC, 69 commits, 3 long methods; CBO 55 for `S3Destination`/`LocalDestination`.
- Co-changes with `export.py` in 16 commits.
- **Not covered by Zulip's 100% coverage rule.**

**Root causes**
- **Temporal coupling inside the function.** Tables must be imported in a fixed order because of foreign keys. The order is explained only in comments.
- **Shared mutable state.** Steps communicate through a mutable `data` dict and module-level ID maps, which need `reset_import_state()` between imports.
- **Duplicated schema knowledge** with `export.py`: a model change needs edits in both.

**Refactoring**
- **Replace Method with Method Object:** an `ImportContext` holding the data and ID maps, passed to explicit step functions run in a declared order.
- **Encapsulate Global State:** the module-level maps become fields of `ImportContext`.
- Longer term, derive the table order and foreign-key remapping from the Django model metadata shared with `export.py`.

**Risk: high.** Coverage is not enforced and the main test file has only 43 tests, yet bugs can corrupt imported organisations. First add characterisation tests (export, import, compare), and then refactor.

## 3. Task 3.3 — Prioritization

| File | Commits | Last 6 months | Fix ratio | Coverage | Test co-change | Owner share | Impact | Risk |
|---|---|---|---|---|---|---|---|---|
| `events.py` | 97 | 8 | 4% | enforced | 85% | 17% | high | low |
| `stripe.py` | 113 | 16 | 18% | enforced, 99 pragmas | 55% | 54% | high | medium-high |
| `registration.py` | 76 | 19 | 11% | enforced | 62% | 36% | medium-high | low-medium |
| `backends.py` | 62 | 11 | 13% | enforced | 65% | 52% | medium | low |
| `import_realm.py` | 69 | 11 | 12% | **not enforced** | 64% | 30% | medium | high |

1. **`events.py`.** Every new feature lands in it, and it is by far the most complex code. Tests are the strongest of the five, so the gain per unit of risk is highest.
2. **`stripe.py`.** Most commits and the highest fix ratio: it slows billing work the most. It is second only because the risk is higher (pragmas, money, one main owner), so it needs smaller steps.
3. **`registration.py`.** Currently the most active file, and the second most complex function. Well tested.
4. **`backends.py`.** Its problem is mostly organisation. The split is cheap and safe, so it fits as a quick win, but the payoff is smaller.
5. **`import_realm.py`.** Changes less, and imports run rarely. Missing coverage makes refactoring risky now; add tests first.
