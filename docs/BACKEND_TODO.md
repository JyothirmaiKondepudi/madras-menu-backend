
## 1. Quick fixes (P0)

| ID | Task | Why | Size |
|---|---|---|---|
| BE-02 | **Make `religion` optional on subproject create, and default `cuisine` to an empty list.** `SubprojectCreate.religion` and `cuisine` are required, but the response schema allows a null religion. | The frontend does not collect religion, so creating an event fails with a 422. | S |
| BE-03 | **Let a client user exist with only a name and email.** Make `phoneNumber` and `preferredContact` optional (and nullable in the table) for clients. | The create-project wizard collects a client name, email and address only. Today a client cannot be created from that. | S |

---

## 2. Core flows (P1)

| ID | Task | Why | Size |
|---|---|---|---|
| BE-04 | **Full invoice document.** Add invoice number, currency, line items (services and equipment, each with name, quantity and unit price), percentage adjustment, legal terms, deliverables, and a snapshot of business and client details taken when the invoice is issued. Compute `totalAmount` from the line items. | The frontend builds, previews and exports a full invoice. The backend stores only `totalAmount`, `depositPercentage` and a due date, so the invoice view, edit and PDF cannot be rebuilt from it. | L |
| BE-05 | **Catering brief on subprojects.** Add venue name and address, diet, allergies, theme, theme notes and event count. Add an "Other" option to the check-constrained event type, venue and service style lists. | The wizard collects all of this and the project page and portal display it. `subprojectVenue` is only a type (Hotel, Home and so on), with no name or address. | M |
| BE-06 | **Atomic project creation.** One endpoint that takes the project, the client (find or create by email), optional events, and an optional first invoice, in one transaction. | `ProjectCreate` has no client field and an invoice can only be billed to a project member, so the shortest path to a first invoice is five separate calls with no rollback: create client, create project, link client, create subproject, create invoice. | M |
| BE-07 | **Business profile, rate card and equipment catalog per org.** Business name, address, EIN, country, logo, socials, websites. Services (name, price, hours, pricing unit of guest, hour, event or tray, category). Equipment (name, amount). | The frontend Profile page, the wizard pickers and every invoice header read these. The backend has nowhere to store them. | L |
| BE-08 | **Pagination, filters and sorting on every list endpoint**, plus optional expansion such as `GET /projects?include=subprojects,invoices,billing`. | Every list returns all rows. The home and projects pages need project, event, invoice and billing data together, and one request beats many calls from the browser. | M |
| BE-09 | **Transition rules for project status**, like the invoice table in `services/invoice_status.py`. Decide how the frontend's six statuses map (see section 6). | Anyone with `project:update` can set any status today, for example Complete back to Proposal. | S |
| BE-10 | **Menu domain tables and endpoints.** Menu, sections and selected dishes (with servings and optional price) attached to a subproject, linked to `menu_items`. | Nothing connects an event to a dish yet, so menu generation and the menu builder have nowhere to store results. This is the core product. | L |

---

## 3. Collaboration (P1)

| ID | Task | Why | Size |
|---|---|---|---|
| BE-11 | **Sharing and invitations.** Invite by email (including people with no account yet), role (primary or viewer, up to 6 viewers), rights, and invite status. | The frontend share dialog and portal depend on this. `POST /projects/{id}/users/{id}` needs an existing user and has no roles or invites. | L |
| BE-12 | **Client portal endpoints.** List events the signed-in client belongs to, view the invoice and price breakdown, approve (the existing `accept` route fits), and save preferences (guest count, allergies, theme notes). | Clients cannot call `PATCH /subprojects`, and the portal currently lives only in browser storage. | L |
| BE-13 | **Limit what a client sees on a shared project.** Review `ProjectOut.clients`, which returns every client user on the project, and trim fields a client should not receive. | A client viewing a shared project would see the other clients' contact details. | S |
| BE-14 | **Activity timeline endpoint.** Read `account_activity` merged with payment events, plus follow-up tracking (last followed up, next scheduled). | The backend writes activity rows but no route reads them. The frontend shows the timeline and follow-up dates. | M |
| BE-15 | **Dashboard analytics endpoints.** Revenue by month and event type, upcoming events, outstanding balance, average spend per guest. | The frontend home charts use hardcoded sample data. | M |
| BE-16 | **Refund endpoint.** Record `Refund_Initiated` and `Refund_Issued`, update the billing summary, and respect the invoice status table. | Refund amounts are counted in totals, but nothing can create a refund, so they are always zero. | M |
| BE-17 | **Scheduled jobs.** Overdue detection with notifications, payment reminders, event reminders. | `overdue` is decided only when billing info is read. Nothing runs when a due date passes. | M |
| BE-18 | **Notification delivery.** Send email (and later push) for the existing notification types, and the follow-up email the frontend modal offers. | Notifications exist only as database rows today. | M |

---

## 4. Production readiness (P2)

| ID | Task | Why | Size |
|---|---|---|---|
| BE-19 | **Deploy the backend** to Cloud Run and Cloud SQL with secrets in Secret Manager, and add CI (there is no `.github`). | In progress: deploy tooling in `plate/deploy/` and `deploy/cloudrun.sh`; CI still missing. | M |
| BE-20 | **Done:** invoice PDFs are generated on download (`GET /invoices/{id}/pdf`) and never written to disk. **Move invoice PDFs off local disk.** Store in Cloud Storage or generate on demand. Decide whether the backend or the frontend produces the real invoice PDF. | Local files vanish on restart and are not shared across instances. The current PDF is a plain text page. | M |
| BE-21 | **One transaction per request.** Services have 38 separate `db.commit()` calls. Have them flush, and commit once at the request boundary, with notifications and activity written in the same transaction. | Creating an invoice commits the invoice, then the notification, then the activity row separately. A failure part-way leaves partial data. | L |
| BE-22 | **Finish centralizing authorization and cache permissions.** One policy helper for "view all or be a member", and an in-memory role-to-permission cache. | The pattern is still repeated in every route, and each request runs several permission queries. | M |
| BE-23 | **Always exclude soft-deleted invoices.** Add one helper for loading invoices, replace the manual `invoiceDeletedAt` checks, and add a test that fails on a raw `db.get(Invoice, ...)`. | A global query filter hides deleted invoices, but `db.get()` skips it, so each use is a chance to leak a deleted invoice. | S |
| BE-24 | **Take API logging off the request path** and add retention. | Each request waits on its own insert into `api_logs`, and the table grows without bound. | M |
| BE-25 | **Pool settings and a real health check.** Set pool size, overflow and `pool_pre_ping`. Make `GET /` run a trivial query. | Cloud SQL has connection limits, and the health check never touches the database. | S |
| BE-26 | **Container hardening.** Non-root user, `HEALTHCHECK`, and run `alembic upgrade head` as a release step instead of on every start. | Several replicas would race to migrate at startup. | S |

---

## 5. Cleanup and carried-over items (P2 to P3)

| ID | Task | Why | Size |
|---|---|---|---|
| BE-27 | **API path style and version.** Decide on `/api/v1`, nested resource paths, and `GET /organizations` instead of `/organizations/all`. The frontend default URL includes `/api`. | Cheaper to settle before the frontend rewrite than after. | M |
| BE-28 | **Harden the dish hierarchy.** Replace the per-ancestor query loop with a recursive query, add an advisory lock, add a check that `from_item_id` differs from `to_item_id`, restrict `relationship_type`, and use the ORM session instead of a raw cursor. | The cycle check can be beaten by two concurrent writes, which would corrupt the tree. | M |
| BE-29 | **Resolve `price_tiers` and `live_stations`.** Build routes and link them to menu items and subprojects, or remove them. | They have models and migrations but no routes or readers. | S |
| BE-30 | **Keep embeddings in sync.** Re-embed a dish when its name, course or tags change, and add a batch backfill job. | Embeddings go stale after edits, and embedding the catalog takes one call per dish. | M |
| BE-31 | **Money type for menu items.** Change `costPerPerson` from float to Decimal in the schemas. | Everything else uses Decimal. Needed for accurate price estimates. | S |
| BE-32 | **Tidy imports and dependencies.** Replace the wildcard imports in 9 routers, remove the reference to the missing `hierarchy/classify.py`, and pin dependency versions. | Wildcard imports hide where names come from, and unpinned dependencies make builds unrepeatable. | S |

---


## Suggested order

1. **Quick fixes:** BE-02, BE-03, BE-23, BE-25, BE-31.
2. **Core flows:** BE-06, BE-05, BE-04, BE-08, BE-07, BE-09, then BE-10.
3. **Collaboration:** BE-11, BE-12, BE-13, BE-14, then BE-15 to BE-18.
4. **Production:** BE-19, BE-20, BE-21, BE-22, BE-24, BE-26.
5. **Cleanup:** BE-27 early if possible, the rest as capacity allows.
