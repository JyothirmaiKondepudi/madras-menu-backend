# Menu Engine: Finalized Implementation Plan (v2)

Merges the menu engine plan (Oct 31, 2026) with what is already built in `madras-menu-backend` (branch `development`, latest commit Oct 23, 2026), and applies the nine decisions made on Nov 1, 2026. Status comes from reading the code and commit messages, not from running the app. Percentages are rough estimates.

What is needed from the product owner is in [MENU_ENGINE_INPUTS_NEEDED.md](MENU_ENGINE_INPUTS_NEEDED.md).

---

## 1. Decisions

| # | Decision | Result | What it means for the build |
|---|---|---|---|
| D1 | Where the engine lives | **Separate service** | New repo, new Cloud Run service, own database and migrations. Talks to the CRM backend only through tokens and IDs. |
| D2 | Who owns dishes | **Each caterer owns its dishes** | `org_id` on every engine table. Dish names, tree, aliases, templates, settings, pair scores and feedback are all per org. The existing 682 dishes become Madras's catalogue. |
| D3 | Menu tables shared with the CRM (BE-10) | **No.** A dish can appear on many menus, but each dish has one unique name per caterer. | The engine stores its own menus, and every menu entry points to one canonical dish. Dish names are unique per org, ignoring case. A per-org alias list maps other spellings to that name, so old and misspelled names from past menus resolve to the same dish. |
| D4 | Tree | **Postgres `ltree`** | A `path` column per dish, indexed with GiST, scoped by org. |
| D5 | Where settings live | **The Settings tab** | A per-org settings table with an edit API, and a section in the existing Settings page of `plate_catering_ui`. |
| D6 | Currency | **Dollars** | `Numeric(12,2)` in the database, whole cents inside the solver. No currency column in v1. |
| D7 | Templates | **All event types** | 18 event types (17 plus "Other"), 6 service styles. See section 4, Phase 2. |
| D8 | Scheduler | **None for v1** | See section 3. |
| D9 | Past-menu data and chef time | **Product owner provides** | Checklist in the inputs file. |

Clarifications received (Nov 2): dishes repeat across menus, but the naming of dishes is unique, so a dish is one record that many menus point to. Every caterer gets a starter library of dishes when they join (section 4, Starter library).

---

## 2. How close is the development?

**The engine is about 5% started. The CRM backend it plugs into is about 75% built.** Nothing engine-specific exists. Because the engine is now a separate service, almost none of the current repo's code moves into it, but several things are reusable as patterns or as data.

| Plan item | Status | Notes |
|---|---|---|
| Python, FastAPI, SQLAlchemy 2, Alembic, Postgres 16 | Pattern exists | Copy the project layout, config validation, test setup and migration conventions from `madras-menu-backend`. |
| Engine service, CI, deploy | Not started | No second service, no CI, no Cloud Run deploy yet. The backend deploy ticket (BE-19) is also open. |
| `ltree` | Not started | The tree today is an adjacency list in `item_relationships` (one parent per dish). |
| OR-Tools CP-SAT | Not started | |
| Per-org dishes | Data exists, structure does not | `menu_items` has 682 global dishes, with no org column. Tags exist as array columns: cuisine, allergens, dietary flags, religion and occasion suitability, spice level, prep method, portion unit, cost per person. |
| Dish fields still missing | Not started | Season, prep time, batch limit, colour, gravy or dry, equipment needed. |
| Hierarchy data | Partly built | The docs say 682 dishes and 88 parent links, so most dishes are still roots. The data lives in the database only, not in the repo. |
| Past menus, aliases | Not started | Past menus are not in the repo. Helper code exists for exact-name duplicates, and embeddings exist for fuzzy matching. |
| Templates, pair scores, feedback | Not started | |
| Event inputs | Built in the CRM | Events store guest count, diet (a list), religion, cuisine, service style, event type, venue type, venue name and address, date, and min and max price per person. |
| Auth, tenancy, versioned API | Built in the CRM | The engine must accept the same login token. See section 5. |
| Planner screen, Settings tab section | Not started | The Next.js app has the event wizard with menu preference steps, and a Settings page with no saved settings. |

---

## 3. Why a scheduler was in the plan, and why v1 doesn't need one

The original plan had two repeating jobs:
- **Nightly pair scores.** Which dishes tend to be served together, calculated from all past menus.
- **Weekly feedback scores.** How chefs' swaps and approvals change each dish's score.

A scheduler only matters if the data is too big to recalculate quickly or if something has to happen at a set time. Neither applies here. Each caterer has hundreds of menus at most, and the calculation takes seconds. So the plan changes:

| Calculation | v1 approach |
|---|---|
| Pair scores | Recalculated after a past-menu import (a command), and updated for just that menu whenever a menu is saved or approved |
| Feedback scores | Updated when a swap or approval is logged |
| Freshness | Worked out at generation time from the dates of past menus, so nothing needs to run |
| Anything missed | A "recalculate" admin command and endpoint |

This removes the scheduler, a moving part to deploy and monitor, from the critical path. Add one later only if recalculation becomes slow. The backend's own scheduled-jobs ticket (BE-17, payment and event reminders) is separate and unaffected.

---

## 4. Architecture

### Service boundary

| Owned by the CRM backend (`madras-menu-backend`) | Owned by the engine service |
|---|---|
| Users, orgs, login and tokens | Dishes, aliases, tree, tags |
| Projects, events (subprojects), invoices, payments | Menu templates for all event types |
| Rate card, tax categories | Generated and saved menus, past menu history |
| | Pair scores, feedback, per-org settings |

Rules:
- **No shared database and no cross-database foreign keys.** The engine stores backend IDs (`event_ref`, `client_ref`) as plain values.
- **The engine does not call the backend.** The planner screen reads the event from the backend and sends the parameters and IDs to the engine in one request.
- **Prices and tax stay in the backend.** The engine returns dishes and cost per person. The backend applies tax and creates invoice lines.

### Integration changes needed in the CRM backend

- Put `org` and `role` in the login token, so the engine can scope requests without calling the backend. (Small change, and separate from the Firebase and sign-in work.)
- Add a small link on events: `menu_ref` (the engine menu ID) and a snapshot of the menu's cost per person. This replaces the large menu-domain ticket (BE-10).
- Later, retire the backend's `menu_items`, `item_relationships` and `embeddings` once the data has moved to the engine.

### Engine layout

```
menu-engine/
  app/
    api/        # /api/v1/menus/generate, /menus/{id}, /menus/{id}/feedback, /dishes, /settings
    models/     # dishes, dish_aliases, templates, menus, menu_dishes, dish_pairs, feedback, engine_settings
    engine/
      templates.py   # Step 1: event -> slot layout
      candidates.py  # Step 2: filters per slot
      scoring.py     # Step 3: fit, freshness, pairing, feedback
      solver.py      # Step 4: OR-Tools model, balance constraints
      pipeline.py    # Steps 1 to 4, returns 3 variants
    config/     # default thresholds and weights (YAML)
  data/import/  # import and clean scripts, alias loader
  migrations/
  tests/
```

### Data design highlights

- **`dishes`**: `org_id`, name (unique per org, case-insensitive), `path ltree`, tags (arrays, with GIN indexes), diet and allergen flags, season, prep time, batch limit, colour, gravy or dry, spice level, cooking method, equipment needed, cost per portion in dollars, active flag, and an embedding.
- **Tree:** the `path` column is the single source of truth. A dish's label is a clean version of its name, with its ID added only when two sibling names collide. Moving a dish updates the paths of its whole subtree, and a dish can never be moved under its own descendant. Levels (for example category, family, dish, variant) are agreed with the chef.
- **`dish_aliases`**: `org_id`, alias text, `dish_id`. An alias can never equal another dish's name. Every chef-approved merge ("Dal Makhni" to "Dal Makhani") is saved, so later imports match automatically.
- **`menus` and `menu_dishes`**: every entry in a menu has a required `dish_id` pointing to one canonical dish, so the same dish can appear on any number of menus. A past-menu import first resolves each written name through the name, then aliases, then embeddings. Names that cannot be resolved wait in an import review list (with the original text) until the chef maps them to a dish or creates a new one. Only resolved entries become menu history, and overlap and freshness use those.
- **Starter library:** a platform-owned, versioned set of dishes, tree and tags that is copied into a caterer's own dishes when they join (see below). After the copy, the caterer's dishes are theirs to edit.
- **`engine_settings`**: per org, versioned, with who changed what and when. Defaults come from YAML. Includes overlap cap, decay periods, score weights, kitchen capacity and available equipment.
- **Every table carries `org_id`**, every query goes through one org-scoping helper, and isolation tests cover each endpoint.

### Starter library

Every caterer starts with a copy of a curated library, so the engine works on day one.

| Aspect | Design |
|---|---|
| **Contents** | Dishes with tags, the tree paths, and dish aliases. The default templates and default settings also copy over. Cost per portion is left empty. |
| **Copy, not share** | Each caterer gets its own rows, with its own org ID. Editing or deleting a dish never affects anyone else. A record of the library version it came from is kept. |
| **Provisioning** | Lazily, the first time the engine sees a new org ID. An idempotent "provision" call is also available, so a failed or repeated run is safe. The CRM backend does not need to call the engine when it creates an org. |
| **Name conflicts** | Names inside the library are unique, so the copy cannot clash. Later additions by a caterer follow the same unique-name rule. |
| **Costs** | Dishes without a cost use category-level estimates in dollars until the caterer enters real costs. The settings page shows how many dishes still lack a cost. |
| **Updates** | Library updates do not overwrite a caterer's data. A newer library version can be offered as an optional import of new dishes only. |
| **Source** | Madras's cleaned catalogue is the likely base. See the open items. |

### Embeddings

The engine needs embeddings for name matching and dish lookup. The current repo uses a local model through Ollama, which will not run on Cloud Run. Pick a hosted embedding service for production and keep the local model for development. Existing vectors must be regenerated if the model changes.

---

## 5. Finalized phases

Total: **14 weeks, plus about 2 weeks of buffer** for the data work. The original estimate was 12 weeks. The extra two weeks come from running a separate service (foundations) and building templates for all event types.

### Phase 0: Foundations (weeks 0 to 2, overlaps Phase 1)
Deliverable: an empty but deployable engine service that accepts a valid login token.
- [ ] New repo from the backend's conventions: config validation, Alembic, tests, lint.
- [ ] CI, and deploy to Cloud Run with its own database. Confirm the database supports `ltree` and `pgvector`.
- [ ] Add `org` and `role` to the backend's login token. Engine verifies the token and scopes every request.
- [ ] Org-scoping helper, permissions (`menu:generate`, `dish:manage`, `engine:settings`), and the tenant isolation test pattern.
- [ ] Choose the production embedding service.

### Phase 1: Dishes and history (weeks 1 to 4)
Deliverable: a clean, tagged, tree-structured dish library per caterer, with all past menus loaded.
- [ ] Create the tables above and the `ltree` extension.
- [ ] Move the existing 682 dishes, 88 parent links and embeddings from the backend into the engine under Madras's org. Verify counts match.
- [ ] Add the missing dish fields and GIN indexes.
- [ ] Unique name rule per org (case-insensitive), with the alias rule that an alias cannot equal another dish's name.
- [ ] Past-menu import: resolve each written name by exact name, then aliases, then embeddings, and queue unresolved names for chef review with the original text.
- [ ] Starter library: curate it from the cleaned Madras catalogue, add the versioned export format, and build the copy-on-join provisioning (idempotent, lazy on first use).
- [ ] Category-level default costs in dollars for dishes without a cost.
- [ ] Chef review loop: export a spreadsheet of proposed merges and tags, import the corrections, save approved merges as aliases.
- [ ] Prefill tags by rules ("paneer" implies vegetarian), chef corrects.
- [ ] Build the tree with the chef, then convert it to `ltree` paths.
- [ ] Fill cost per portion in dollars, with category estimates where real costs are missing.
- [ ] Back up the dish and tree data as a versioned export.

### Phase 2: Templates and filters for all event types (weeks 5 to 7)
Deliverable: for any event, the engine returns the slot layout and valid candidates per slot.
- [ ] One base template per event type (Breakfast, Wedding Lunch, Wedding Dinner, Anniversary, Birthday, Cocktail Hour, Mehendi, Haldi, Ceremony Refreshments, Vidai, Welcome Dinner, Welcome Lunch, Baarat, Walima, Graduation, Housewarming, High Tea, and an "Other" fallback).
- [ ] Six service-style modifiers (Buffet, Plated, Family Style, Live Stations, Butler Passed, Other) that change slot counts and portion rules. This is 24 definitions instead of 108 combined templates.
- [ ] Diet, religion, allergen and budget handled as filters and constraints, not as separate templates.
- [ ] Filters per slot: diet, religion, allergens, cuisine, budget, season (from the event date), equipment, guest count.
- [ ] Greedy picker so chefs can review early menus, and `POST /api/v1/menus/generate`.
- [ ] Chef sign-off on each event type's layout.

### Phase 3: Scoring and solver (weeks 8 to 10)
Deliverable: complete, balanced, fresh menus in under 0.5 s, three variants per request.
- [ ] Fit, freshness, pairing and feedback scores, using the on-write updates from section 3.
- [ ] OR-Tools model: slot filling, cost cap in whole cents, kitchen capacity.
- [ ] Balance constraints: gravy base, colour, dry versus gravy, spice, cooking method.
- [ ] Overlap cap against the client's last 5 menus, matched by `client_ref`.
- [ ] Three variants in parallel with different freshness weights, run in a process pool.
- [ ] Settings read from the per-org table.
- [ ] Failure path: relax soft rules in order, then report which hard rule blocked the request.
- [ ] Fallback pairing rules from tags when a caterer has little history.

### Phase 4: API, Settings tab and planner screen (weeks 11 to 12)
Deliverable: planners can generate, compare, edit and save menus, and tune settings themselves.
- [ ] Endpoints: save menu, swap a dish, feedback, dish lookup, settings read and update.
- [ ] Planner screen in the existing Next.js app: parameters prefilled from the event, three variants side by side, swap, save.
- [ ] Settings tab section: overlap cap, decay periods, weights, kitchen capacity, equipment, with validation and a change history.
- [ ] Log every swap and approval to feedback.
- [ ] On save, store `menu_ref` and the cost-per-person snapshot on the event in the backend.
- [ ] "Why this dish" explanation per pick.

### Phase 5: Pilot and tuning (weeks 13 to 14)
Deliverable: engine used on real events with tuned settings.
- [ ] Run on 10 to 20 real events alongside the manual process.
- [ ] Tune overlap cap, decay periods and weights through the Settings tab.
- [ ] Review unresolved dish names and add aliases.

---

## 6. Acceptance criteria

| Criterion | Target |
|---|---|
| Latency (p95, no cache warm-up) | Under 0.5 s per variant |
| Hard-rule violations (diet, budget, balance) | Zero |
| Overlap with client's last 5 menus | Below the configured cap on every menu |
| Chef acceptance | At least 1 of 3 variants accepted with 2 or fewer swaps, in 80% of events |
| Solver success | A valid menu found within 2 s for 99% of requests |
| Tenant isolation | One caterer's dishes, aliases, menus, settings and feedback never appear for another |
| Name memory | A name merged once is matched automatically on every later import |
| Unique names | No two dishes in one caterer's library share a name, ignoring case, and no alias duplicates a dish name |
| Starter library | A new caterer can generate a valid menu within minutes of joining, using only the copied library, and their edits never change another caterer's data |
| Coverage | Every event type returns a valid menu |
| Reproducibility | Dish and tree data can be rebuilt from a versioned export |

Tests: unit tests per step, golden menus covering every event type, edge cases (all-Jain events, very low budgets, 2,000+ guests, venues without a tandoor), tree move and `ltree` path tests, and a load test with 50 concurrent requests.

---

## 7. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Past menus are inconsistent or on paper | Phase 1 slips 2 to 4 weeks | Request the export in week 0. Aliases and embeddings do the matching, and the chef approves merges. |
| Per-caterer history is thin | Weak pairing and freshness scores | Fallback tag-based pairing rules, and ask the chef to author a starting set. |
| Starter library does not fit other caterers' cuisines or regions | New caterers delete or rewrite most of it | Tag each dish by cuisine and region, and let a caterer choose which groups to copy. |
| Ownership of the Madras dishes is unclear | Dispute or legal risk when copied to other caterers | Get written agreement before using the Madras catalogue as the starter library. |
| Copied dishes lack costs | Budget constraint is unreliable for new caterers | Category-level defaults and a visible "dishes missing a cost" count in settings. |
| Templates for all 18 event types | More chef time, longer Phase 2 | Base template plus style modifiers, and treat "Other" as a generic fallback. |
| Sparse hierarchy (88 links for 682 dishes) | Tree-based rules have little to work with | Build the tree with the chef in Phase 1. |
| Local embedding model unavailable in production | Imports and lookup break | Choose a hosted service in Phase 0. |
| Token contract between the two services | Requests rejected or unscoped | Add org and role to the token early, with tests on both sides. |
| Dish and tree data lives only in the backend database | Data loss, and no reproducible rebuild | Versioned export and database backups before the move. |
| Two services to run | More operational work | Shared conventions, one CI template, health checks on both. |
| CPU-bound solves block the API | Latency target missed | Process pool, early load test, Cloud Run CPU sizing. |
| Chefs don't trust the output | Low adoption | Show why each dish was picked, and run the pilot alongside the manual process. |

---

## 8. Open items

| Item | Needed by |
|---|---|
| Who owns the starter library, and whether the Madras dishes may be shared with other caterers | Phase 1 |
| Scope of the starter library: how many dishes, which cuisines and regions | Phase 1 |
| Which caterers besides Madras take part in the pilot | Phase 1 |
| Production embedding service | Phase 0 |
| Who may edit settings (vendor role, or a narrower one) | Phase 4 |
