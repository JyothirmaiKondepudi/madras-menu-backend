## Summary

| ID | Priority | Size | Ticket |
|---|---|---|---|
| [A1](#a1) | P0 Blocker | Small | Fix the typo that breaks organization creation |
| [A2](#a2) | P0 Blocker | Small | Return the updated organization from PATCH |
| [A3](#a3) | P0 Blocker | Medium | Add tests for the organizations router |
| [A4](#a4) | P0 Blocker | Small | Add CORS middleware, configured by environment variable |
| [A5](#a5) | P0 Blocker | Medium | Make project access consistent for clients and vendors |
| [A6](#a6) | P1 Important | Small | Set the organization on newly created users |
| [B1](#b1) | P0 Blocker | Large | Build one org-scoping layer and apply it to every write |
| [B2](#b2) | P0 Blocker | Medium | Scope the unscoped list and view-all endpoints by org |
| [B3](#b3) | P0 Blocker | Small | Validate roles on user creation and restrict who can create orgs |
| [B4](#b4) | P1 Important | Small | Stop returning raw database errors to clients |
| [B5](#b5) | P1 Important | Small | Validate required configuration at startup |
| [B6](#b6) | P1 Important | Medium | Add login rate limiting and a token revocation story |
| [B7](#b7) | P1 Important | Medium | Make the tenant columns required |
| [B8](#b8) | P0 Blocker | Medium | Write a cross-tenant test suite |
| [C1](#c1) | P1 Important | Small | Add indexes on foreign key columns |
| [C2](#c2) | P1 Important | Medium | Store all money the same way |
| [C3](#c3) | P2 Planned | Medium | Standardize timestamps and add audit columns |
| [C4](#c4) | P2 Planned | Medium | Replace Postgres enums with lookup tables or check constraints |
| [C5](#c5) | P1 Important | Medium | Define delete behavior and soft-delete financial records |
| [C6](#c6) | P1 Important | Medium | Make billing_info always correct |
| [C7](#c7) | P1 Important | Medium | Validate invoice relationships and status changes |
| [C8](#c8) | P2 Planned | Medium | Harden the dish hierarchy (item_relationships) |
| [C9](#c9) | P3 Cleanup | Large | Decide on a single ID type |
| [C10](#c10) | P2 Planned | Small | Resolve the orphan tables |
| [C11](#c11) | P1 Important | Large | Add the menu domain: menus, selections and invoice line items |
| [D1](#d1) | P1 Important | Large | Use one transaction per request |
| [D2](#d2) | P1 Important | Medium | Centralize authorization and cache permissions |
| [D3](#d3) | P2 Planned | Medium | Take API logging off the request path |
| [D4](#d4) | P1 Important | Medium | Stop storing invoice PDFs on local disk |
| [D5](#d5) | P2 Planned | Small | Configure the database pool and a real health check |
| [D6](#d6) | P2 Planned | Medium | Keep embeddings in sync and add a batch endpoint |
| [D7](#d7) | P3 Cleanup | Small | Tidy the routers and services |
| [E1](#e1) | P1 Important | Medium | Add pagination, filtering and sorting to list endpoints |
| [E2](#e2) | P2 Planned | Medium | Version the API and make resource paths consistent |
| [E3](#e3) | P2 Planned | Small | Return org and role on the current-user response |
| [F1](#f1) | P2 Planned | Small | Harden the container and move migrations out of startup |
| [F2](#f2) | P3 Cleanup | Small | Fix stale references and dependencies |

## Track A: Bugs and frontend blockers

Things that are broken today or stop the frontend from connecting. Mostly small fixes.

### A1

**Fix the typo that breaks organization creation**

- **Priority:** P0 Blocker
- **Size:** Small
- **What to do:** The service reads new_org.orgDisbaled, but the schema field is orgDisabled. Fix the spelling.
- **Why it matters:** POST /organizations raises AttributeError on every call, so no organization can be created through the API.
- **Where:** `services/organizations.py:27`

### A2

**Return the updated organization from PATCH**

- **Priority:** P0 Blocker
- **Size:** Small
- **What to do:** The route returns update_org_info, which is the route function itself. Return updated_org_info.
- **Why it matters:** The response cannot be serialized, so every successful org update ends in a 500 even though the row changed.
- **Where:** `routes/organizations.py (update_org_info)`

### A3

**Add tests for the organizations router**

- **Priority:** P0 Blocker
- **Size:** Medium
- **What to do:** Create test_organizations.py covering create, get, update, delete, and the own-org versus other-org permission rules. Include regression tests for A1 and A2.
- **Why it matters:** The router has no tests at all, which is how two always-failing endpoints shipped.
- **Where:** `tests/test_organizations.py (new)`

### A4

**Add CORS middleware, configured by environment variable**

- **Priority:** P0 Blocker
- **Size:** Small
- **What to do:** Register CORSMiddleware with an allowed-origins list from an env var. Allow the Authorization header and the methods the API uses.
- **Why it matters:** The Next.js frontend runs on a different origin. Without CORS headers the browser blocks every call, so nothing can connect.
- **Where:** `main.py`

### A5

**Make project access consistent for clients and vendors**

- **Priority:** P0 Blocker
- **Size:** Medium
- **What to do:** Decide one source of truth. Either auto-link the client and vendor into user_projects when a project is created, or drop user_projects and derive access from projects.client_id and vendor_on_project. Update GET /projects and /projects/users/{id} to use the same rule.
- **Why it matters:** Today a client who owns a new project cannot see it in GET /projects, because that route reads user_projects and creation never populates it. The two routes give different answers for the same user.
- **Where:** `services/projects.py`, `routes/projects.py`, `models/project.py`

### A6

**Set the organization on newly created users**

- **Priority:** P1 Important
- **Size:** Small
- **What to do:** In add_new_user, copy the creating vendor's userOrg onto the new user.
- **Why it matters:** Users created through the API currently have no org. They fall outside every org-scoped query and cannot be reasoned about for tenancy.
- **Where:** `services/users.py`, `routes/users.py`

## Track B: Tenant isolation and security

The product is multi-tenant, but only list endpoints respect the tenant boundary. These tickets close the cross-organization gaps.

### B1

**Build one org-scoping layer and apply it to every write**

- **Priority:** P0 Blocker
- **Size:** Large
- **What to do:** Add a helper that scopes a query to the caller's org, and a dependency that loads a project, subproject, invoice or user and returns 404 if it is outside the caller's org. Use it on PATCH and DELETE for projects, subprojects, invoices and users, and on POST for subprojects, invoices and payments (verify the parent project and invoice belong to the caller's org).
- **Why it matters:** Right now a vendor in Org A can edit or delete Org B's data by guessing an id, and can attach invoices or payments to Org B's projects. This is the largest security gap in the service.
- **Where:** `routes/*`, `services/*`, `auth/dependencies.py`

### B2

**Scope the unscoped list and view-all endpoints by org**

- **Priority:** P0 Blocker
- **Size:** Medium
- **What to do:** Filter GET /users, GET /users/{id}, GET /billing-history and GET /billing-info by the caller's org on the view-all branch.
- **Why it matters:** These return every tenant's data to any vendor, including customer names, emails and payment history.
- **Where:** `services/users.py`, `services/billing_history.py`, `services/billing_info.py`

### B3

**Validate roles on user creation and restrict who can create orgs**

- **Priority:** P0 Blocker
- **Size:** Small
- **What to do:** Replace the free-string role with an allowed set. Decide which roles a vendor may assign. Gate org creation to a platform-level permission instead of any vendor.
- **Why it matters:** Any vendor can currently create more vendor accounts with arbitrary role strings, and any vendor holds org:create, so one compromised vendor account can spread access.
- **Where:** `schemas/user.py`, `services/users.py`, `auth/permissions.py`

### B4

**Stop returning raw database errors to clients**

- **Priority:** P1 Important
- **Size:** Small
- **What to do:** Map IntegrityError to specific, safe messages (duplicate email, referenced record exists) and log the full error server-side only.
- **Why it matters:** The handler returns exc.orig, which exposes table, column and constraint names. That helps an attacker and gives the frontend nothing usable to show.
- **Where:** `main.py (handle_integrity_error)`

### B5

**Validate required configuration at startup**

- **Priority:** P1 Important
- **Size:** Small
- **What to do:** Fail fast if SECRET_KEY or DATABASE_URL is missing or too weak. Load settings through one typed settings object.
- **Why it matters:** A missing SECRET_KEY currently surfaces as an error on the first login. A missing DATABASE_URL crashes with an unhelpful message at import time.
- **Where:** `auth/security.py`, `database.py`

### B6

**Add login rate limiting and a token revocation story**

- **Priority:** P1 Important
- **Size:** Medium
- **What to do:** Rate-limit /auth/login per IP and per email. Add a way to invalidate tokens (token version on the user, or short-lived access plus refresh tokens).
- **Why it matters:** Nothing slows password guessing today. Tokens last 12 hours and cannot be revoked, which is a long exposure window after a leak or a password change.
- **Where:** `auth/routes.py`, `auth/security.py`

### B7

**Make the tenant columns required**

- **Priority:** P1 Important
- **Size:** Medium
- **What to do:** Backfill projects.organization_id and user_data.user_org, then set them NOT NULL. Also settle how organizations.org_vendor relates to the other two pointers.
- **Why it matters:** Three nullable columns describe tenancy. Rows with a null org match only other null-org rows and escape normal scoping, so the isolation rules rely on data that may be missing.
- **Where:** `models/project.py`, `models/user.py`, `models/organizations.py`, `new migration`

### B8

**Write a cross-tenant test suite**

- **Priority:** P0 Blocker
- **Size:** Medium
- **What to do:** Create two orgs with a vendor each. For every endpoint, assert that Org A's vendor gets 404 or 403 for Org B's records on read, update, delete and create.
- **Why it matters:** No test checks tenant boundaries today. This suite proves B1 and B2 work and stops the leak from coming back.
- **Where:** `tests/test_tenant_isolation.py (new)`

## Track C: Data model

Schema changes. Do these before production data builds up, since each gets harder to change later.

### C1

**Add indexes on foreign key columns**

- **Priority:** P1 Important
- **Size:** Small
- **What to do:** Index projects.organization_id, client_id, vendor_on_project; subprojects.project_associated_to; invoices.project_associated_to, invoice_assigned_to, subproject_id; billing_history.invoice_id; account_activity.project_id; user_data.user_org; and notifications (user_id, read_at).
- **Why it matters:** Postgres does not index foreign keys on its own. Every org-scoped list and every permission-filtered query joins on these columns, so they slow down as data grows.
- **Where:** `new Alembic migration`

### C2

**Store all money the same way**

- **Priority:** P1 Important
- **Size:** Medium
- **What to do:** Pick integer cents or Numeric and use it for invoices, billing_info, billing_history and menu costs. Remove the cents-to-dollars conversion in billing_history.
- **Why it matters:** Invoice amounts are floats, payments are integer cents, and menu costs are Numeric. Floats cause rounding errors in totals, and the mixed units already needed a manual conversion.
- **Where:** `models/invoice.py`, `models/billing_*.py`, `services/billing_history.py`

### C3

**Standardize timestamps and add audit columns**
p
- **Priority:** P2 Planned
- **Size:** Medium
- **What to do:** Use timezone-aware columns everywhere. Add created_at and updated_at to projects, subprojects, invoices and user_data.
- **Why it matters:** Most columns are naive while some are timezone-aware, and services write aware values into naive columns. Invoices and projects have no creation or edit time at all.
- **Where:** `all models`, `new migration`

### C4

**Replace Postgres enums with lookup tables or check constraints**

- **Priority:** P2 Planned
- **Size:** Medium
- **What to do:** Move subproject type, venue, event and religion out of native enums. Fix the typos (Mueseum, cockatail hour). Define each value list once and share it across the model and the schemas.
- **Why it matters:** Enum values are hard to change in Postgres, the typos are now part of the API contract, and the event values are catering-specific, which blocks the plan to support other industries. The same list is copied across three schemas.
- **Where:** `models/subproject.py`, `schemas/subproject.py`

### C5

**Define delete behavior and soft-delete financial records**

- **Priority:** P1 Important
- **Size:** Medium
- **What to do:** Set ondelete rules on every foreign key. Add a deleted_at flag for invoices and billing_history instead of hard deleting.
- **Why it matters:** Most foreign keys default to NO ACTION, so deleting a project with subprojects fails with a 409. Financial records should never disappear, for audit and tax reasons.
- **Where:** `models/*`, `services/*`

### C6

**Make billing_info always correct**

- **Priority:** P1 Important
- **Size:** Medium
- **What to do:** Either turn billing_info into a view or compute it at read time, or recompute it on every invoice create, update and delete as well as on payments. Lock the row during recompute. Implement the overdue status, which is never set today.
- **Why it matters:** It only updates when a payment is recorded, so total_invoiced goes stale after any invoice change. Two simultaneous payments can overwrite each other.
- **Where:** `services/billing_history.py`, `services/invoices.py`

### C7

**Validate invoice relationships and status changes**

- **Priority:** P1 Important
- **Size:** Medium
- **What to do:** Check that invoiceAssignedTo is a member of the project and that subprojectId belongs to projectAssociatedTo. Add an allowed-transitions table for invoice and project status, and make accept and reject idempotent.
- **Why it matters:** Today an invoice can be assigned to anyone and linked to another project's subproject, and PATCH can set any status. A client can accept an invoice twice, which sends duplicate notifications.
- **Where:** `services/invoices.py`, `schemas/invoice.py`

### C8

**Harden the dish hierarchy (item_relationships)**

- **Priority:** P2 Planned
- **Size:** Medium
- **What to do:** Add a check that from_item_id differs from to_item_id, restrict relationship_type to known values, replace the Python ancestor loop with a recursive CTE, and serialize writes with an advisory lock. Use the ORM session instead of a raw psycopg2 cursor.
- **Why it matters:** The cycle check runs one query per ancestor and can be beaten by two concurrent writes, which would corrupt the tree. Raw cursors bypass the ORM and its transaction handling.
- **Where:** `hierarchy/mutations.py`, `services/item_relationships.py`

### C9

**Decide on a single ID type**

- **Priority:** P3 Cleanup
- **Size:** Large
- **What to do:** Choose whether the menu tables keep text IDs inherited from Prisma or move to native UUIDs, and record the decision. Migrate only if you choose to.
- **Why it matters:** Menu tables use text, CRM tables use UUID. Joins across them need casts, and the mismatch will matter once menus link to subprojects.
- **Where:** `models/menu_item.py`, `tax_category.py`, `item_relationship.py`

### C10

**Resolve the orphan tables**

- **Priority:** P2 Planned
- **Size:** Small
- **What to do:** Either build services and routes for price_tiers and live_stations and link them to menu_items and subprojects, or remove them.
- **Why it matters:** They have models and migrations but no routes, no relationships and no readers. They look like features that do not exist.
- **Where:** `models/price_tier.py`, `models/live_station.py`

### C11

**Add the menu domain: menus, selections and invoice line items**

- **Priority:** P1 Important
- **Size:** Large
- **What to do:** Design tables that attach a menu to a subproject (menu, section, selected dish with quantity and price), and add invoice line items that carry tax from tax_categories. Add the matching endpoints.
- **Why it matters:** This is the core product. Right now nothing connects a subproject to a dish, and an invoice is a single amount with no breakdown, so menu generation has nowhere to store its output.
- **Where:** `new models`, `migration`, `routes`, `services`

## Track D: Architecture and performance

Structural changes that make the code safer to extend and cheaper to run.

### D1

**Use one transaction per request**

- **Priority:** P1 Important
- **Size:** Large
- **What to do:** Have services flush instead of commit. Commit once at the request boundary. Write notifications and activity rows in the same transaction, or through a transactional outbox if they need to be asynchronous.
- **Why it matters:** Creating one invoice makes three separate commits plus a file write. A failure part-way leaves an invoice with no PDF, notification or activity record, and nothing rolls it back.
- **Where:** `services/*`, `database.py`

### D2

**Centralize authorization and cache permissions**

- **Priority:** P1 Important
- **Size:** Medium
- **What to do:** Replace the repeated has-permission-or-in-project-ids checks (about 15 copies) with shared policy helpers. Cache the role-to-permission map in memory and invalidate it when permissions change. Avoid loading user.projects when it is not needed.
- **Why it matters:** Duplicated checks are how the tenancy gaps happened. Each request also runs a user query, one or more permission queries and a lazy relationship load.
- **Where:** `auth/dependencies.py`, `routes/*`

### D3

**Take API logging off the request path**

- **Priority:** P2 Planned
- **Size:** Medium
- **What to do:** Write api_logs through a background task or queue, redact sensitive query parameters, and add retention (monthly partitions or a cleanup job).
- **Why it matters:** Every request waits on a database insert on its own connection, which adds latency and uses pool connections. The table also grows without limit.
- **Where:** `main.py`, `services/api_log_activity.py`, `models/api_logs.py`

### D4

**Stop storing invoice PDFs on local disk**

- **Priority:** P1 Important
- **Size:** Medium
- **What to do:** Generate the PDF on demand from the database, or upload it to Cloud Storage and serve a signed URL. Do not rewrite the file on every update.
- **Why it matters:** The target is GCP with multiple instances. Local files vanish on restart and are not shared between replicas, so downloads will fail in production. Generating on demand is cheap and always current.
- **Where:** `services/invoice_pdf.py`, `routes/invoices.py`

### D5

**Configure the database pool and a real health check**

- **Priority:** P2 Planned
- **Size:** Small
- **What to do:** Set pool_size, max_overflow and pool_pre_ping on the engine. Make the health endpoint run a trivial query.
- **Why it matters:** The default pool is untuned for Cloud SQL connection limits, and the current health check returns ok even when the database is down.
- **Where:** `database.py`, `main.py`

### D6

**Keep embeddings in sync and add a batch endpoint**

- **Priority:** P2 Planned
- **Size:** Medium
- **What to do:** Re-embed a dish when its name, course or tags change. Add a batch or backfill job. Set ondelete on the embeddings foreign key. Read the embedding model and dimension from config.
- **Why it matters:** Embeddings go stale after edits, embedding the catalog takes one HTTP call per dish, and an embedded dish cannot be deleted.
- **Where:** `embeddings/service.py`, `embeddings/model.py`

### D7

**Tidy the routers and services**

- **Priority:** P3 Cleanup
- **Size:** Small
- **What to do:** Replace import * with explicit imports, remove print() debugging, and move validation such as the final-invoice check from the route into the service.
- **Why it matters:** Wildcard imports hide where names come from, and logic in routes cannot be reused or tested without HTTP.
- **Where:** `routes/*`, `services/users.py`, `services/projects.py`

## Track E: API design for the frontend

Make the contract predictable before the frontend depends on it. Changing it later breaks clients.

### E1

**Add pagination, filtering and sorting to list endpoints**

- **Priority:** P1 Important
- **Size:** Medium
- **What to do:** Add limit, cursor or offset, and sort parameters. Start with menu-items, users, invoices, billing-history, notifications and api logs.
- **Why it matters:** Every list returns all rows. Menu items and billing history will grow into the thousands and the frontend will choke on them.
- **Where:** `routes/*`, `services/*`, `schemas/*`

### E2

**Version the API and make resource paths consistent**

- **Priority:** P2 Planned
- **Size:** Medium
- **What to do:** Mount everything under /api/v1. Use nested paths such as /projects/{id}/subprojects instead of /subprojects/projects/{id}. Replace /organizations/all with GET /organizations.
- **Why it matters:** Path styles vary route to route. A version prefix lets you change the contract later without breaking the shipped frontend. Do this before the frontend integration hardens.
- **Where:** `main.py`, `routes/*`

### E3

**Return org and role on the current-user response**

- **Priority:** P2 Planned
- **Size:** Small
- **What to do:** Add userOrg and role to UserOut and /auth/me, and consider returning the user's permission names.
- **Why it matters:** The frontend needs these to show or hide features and to know which tenant it is in. Today it would have to guess.
- **Where:** `schemas/user.py`, `auth/routes.py`

## Track F: Operations and housekeeping

Deployment hygiene.

### F1

**Harden the container and move migrations out of startup**

- **Priority:** P2 Planned
- **Size:** Small
- **What to do:** Run as a non-root user, add a HEALTHCHECK, and run alembic upgrade head as a separate release step instead of at every container start.
- **Why it matters:** With several replicas, each one tries to migrate at boot and they race. Running as root is an unnecessary risk.
- **Where:** `Dockerfile`, `docker-compose.yml`

### F2

**Fix stale references and dependencies**

- **Priority:** P3 Cleanup
- **Size:** Small
- **What to do:** requirements.txt mentions hierarchy/classify.py, which does not exist. Pin dependency versions and register MenuItemEmbedding in models/__init__.py.
- **Why it matters:** Unpinned dependencies make builds unrepeatable, and the missing import is why the embedding model has to be registered separately in the Alembic env.
- **Where:** `requirements.txt`, `models/__init__.py`, `alembic/env.py`

## Suggested order of work

1. **Week 1, stop the bleeding.** A1 to A6 and B3. Small fixes that unblock the frontend and close the easiest privilege escalation.
2. **Weeks 1 to 3, tenant isolation.** B1, B2, B7, B8 together. B1 is the foundation, and B8 proves it works.
3. **Weeks 3 to 5, schema.** C1, C2, C5, C6, C7 in one migration series, before real data accumulates and every change gets harder.
4. **Weeks 4 to 8, architecture.** D1 and D2 first, because they change how every service is written. Then D4, E1, E2.
5. **Product.** C11 (menu and line-item tables) can start in parallel once the tenant model is settled. It is the largest piece of new work.
