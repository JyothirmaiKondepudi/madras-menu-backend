# Menu Engine: To-Do List and Where to Start

A working checklist drawn from [MENU_ENGINE_PLAN.md](MENU_ENGINE_PLAN.md). Items marked **[You]** need the product owner or head chef. Items marked **[Dev]** are engineering work. Chef and data details are in [MENU_ENGINE_INPUTS_NEEDED.md](MENU_ENGINE_INPUTS_NEEDED.md).

---

## Start here (this week)

**[You]**
- [ ] Name the head chef and confirm weekly hours (see inputs B1).
- [ ] Choose the engine service name (C5).
- [ ] Decide who owns the starter library and whether the Madras dishes may be shared with other caterers (C2a).
- [ ] Start collecting every past menu, paper ones first (A1, A2).
- [ ] Confirm the 682 current dishes are all Madras's (A4).
- [ ] Share a recent database dump (A5).
- [ ] Give Google Cloud access and say where the new repo lives (D1, D2).

**[Dev]**
- [ ] Create the new repo with the backend's conventions: validated config, Alembic, tests, lint.
- [ ] Set up CI.
- [ ] Add `org` and `role` to the backend's login token, with a test.
- [ ] Write the engine's token check and the org-scoping helper, with the first tenant isolation test.
- [ ] Deploy an empty service to Cloud Run with its own database. Confirm `ltree` and `pgvector` work there.
- [ ] Pick the hosted embedding service for production.

**First milestone:** an empty engine service is deployed, accepts a valid login token, and rejects another org's requests.

---

## 1. Foundations (weeks 0 to 2)

- [ ] Repo, config validation, Alembic, tests, lint
- [ ] CI and Cloud Run deploy
- [ ] Separate database with `ltree` and `pgvector`
- [ ] Token verification and org scoping on every query
- [ ] Permissions: `menu:generate`, `dish:manage`, `engine:settings`
- [ ] Tenant isolation test pattern
- [ ] Hosted embedding service chosen and connected

## 2. Backend changes (small, do early)

- [ ] `org` and `role` in the login token
- [ ] `menu_ref` and cost-per-person snapshot on events (migration, schema, endpoint)
- [ ] Close the menu-domain ticket (BE-10) as replaced by the engine
- [ ] Later: retire `menu_items`, `item_relationships` and the embeddings code, after the data move is verified

## 3. Dishes and history (weeks 1 to 4)

**Tables**
- [ ] `dishes` with org ID, unique name per org (ignoring case), `ltree` path, tag arrays and GIN indexes
- [ ] New dish fields: season, prep time, batch limit, colour, gravy or dry, equipment
- [ ] `dish_aliases` (an alias can never equal a dish name)
- [ ] `menus` and `menu_dishes` (every entry points to one dish)
- [ ] Import review list for unresolved names
- [ ] `menu_templates`, `dish_pairs`, `feedback`
- [ ] `engine_settings` with version history
- [ ] Starter library tables and version record

**Data move**
- [ ] Copy the 682 dishes, 88 parent links and embeddings into the engine under Madras's org
- [ ] Check counts match
- [ ] Save a versioned export and a database backup

**Import and cleanup**
- [ ] Past-menu import: exact name, then aliases, then embeddings
- [ ] Spreadsheet export and import for tags and name merges
- [ ] Tag prefill rules
- [ ] Tree builder that produces `ltree` paths, with safe subtree moves
- [ ] Category default costs in dollars

**Starter library**
- [ ] Curate it from the cleaned Madras catalogue
- [ ] Define the versioned export format
- [ ] Build the copy-on-join step (lazy, safe to repeat)

## 4. Templates and filters (weeks 5 to 7)

- [ ] Base template for each of 18 event types
- [ ] Six service-style modifiers
- [ ] Filters per slot: diet, religion, allergens, cuisine, budget, season, equipment, guest count
- [ ] Greedy picker
- [ ] `POST /api/v1/menus/generate`
- [ ] Chef sign-off on every layout

## 5. Scoring and solver (weeks 8 to 10)

- [ ] Fit, freshness, pairing and feedback scores, updated on save and on feedback
- [ ] OR-Tools model: slots, cost cap in whole cents, kitchen capacity
- [ ] Balance rules: gravy base, colour, dry or gravy, spice, cooking method
- [ ] Overlap cap against the client's last 5 menus
- [ ] Three variants in parallel in a process pool
- [ ] Soft-rule relaxation, with a report of the blocking hard rule
- [ ] Fallback pairing rules for thin history
- [ ] "Why this dish" explanation
- [ ] Recalculate command and endpoint

## 6. API and frontend (weeks 11 to 12)

**Engine API**
- [ ] Save menu, get menu, swap a dish, feedback
- [ ] Dish lookup and CRUD, tree moves
- [ ] Import review actions
- [ ] Settings read and update with history
- [ ] Provisioning

**`plate_catering_ui`**
- [ ] Engine API client with the same login token and an environment variable for the URL
- [ ] Planner screen: prefilled parameters, three variants, swap, save
- [ ] Settings tab section with validation and history
- [ ] Saved menu shown on the event page
- [ ] Optional: unresolved-names screen and a missing-costs count

## 7. Pilot (weeks 13 to 14)

- [ ] Run on 10 to 20 real events alongside the manual process **[You]**
- [ ] Review menus and record swaps **[You]**
- [ ] Tune settings through the Settings tab
- [ ] Add aliases for names still unresolved

## 8. Tests (build alongside each phase)

- [ ] Unit tests per step
- [ ] Golden menus covering every event type
- [ ] Edge cases: all-Jain, very low budgets, 2,000+ guests, no tandoor
- [ ] `ltree` path and move tests
- [ ] Tenant isolation tests for every endpoint
- [ ] Load test with 50 concurrent requests

---

## Done means

- [ ] p95 under 0.5 s per variant
- [ ] Zero hard-rule violations
- [ ] Overlap below the cap on every menu
- [ ] Chef accepts at least 1 of 3 variants with 2 or fewer swaps in 80% of events
- [ ] A valid menu within 2 s for 99% of requests
- [ ] No data visible across caterers
- [ ] A new caterer can generate a valid menu within minutes of joining
- [ ] Every event type returns a valid menu

## Not building in v1

- Scheduler (scores update on save and on feedback)
- Shared menu tables with the CRM
- Multi-currency
