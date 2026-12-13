# Menu Engine: What I Need From You

A checklist of the data, access and decisions only you (or the head chef) can provide. Dates are weeks counted from project start (week 0) in [MENU_ENGINE_PLAN.md](MENU_ENGINE_PLAN.md). The earlier an item arrives, the less the schedule slips. Past menus and chef time are the biggest risks.

**Legend:** P0 blocks the start, P1 blocks a phase, P2 can follow later.

---

## A. Data

| # | Need | Detail | Priority | Needed by |
|---|---|---|---|---|
| A1 | **Past menus export** | Every past event menu you can get, in any format (spreadsheet, PDF, photos of paper, or exports). For each menu: date, event type, service style, guest count, client name or email, dishes served as written, and price per person if known. | P0 | Week 1 |
| A2 | **How far back, and how many** | Tell me the date range and the approximate number of menus. This sizes the import work. | P0 | Week 0 |
| A3 | **Client identity on each past menu** | The overlap rule ("not the same as the client's last 5 menus") needs each menu tied to a client. A name or email per menu is enough. | P1 | Week 2 |
| A4 | **Confirm the current dish list** | The database holds 682 dishes and 88 parent links. Confirm these are all Madras's, and say whether any should be removed. | P0 | Week 1 |
| A5 | **Database access** | A recent dump of the current database (read only is fine), so I can move the dishes, links and embeddings. | P0 | Week 1 |
| A6 | **Cost per portion in dollars** | For each dish if you have it, or by category (starters, mains, breads, desserts and so on) as an estimate. | P1 | Week 3 |
| A7 | **Equipment and kitchen limits** | Equipment you own or venues usually lack (tandoor, live counters, chafing dishes), and how many dishes of each type your kitchen can run at once. | P1 | Week 3 |
| A8 | **Budget ranges** | Typical price per person bands for each event type and service style, in dollars. | P1 | Week 5 |
| A9 | **20 or more golden menus** | Real events with chef-approved menus, at least one per event type (18 types including "Other"), to test against. Can overlap with A1. | P1 | Week 6 |

---

## B. Chef time (named person, hours per week)

| # | Need | Detail | Priority | Needed by |
|---|---|---|---|---|
| B1 | **Name the chef and confirm hours** | Who is the head chef contact, and roughly how many hours a week can they give for 14 weeks? Suggested: 4 to 6 hours in weeks 1 to 4, 3 to 4 hours in weeks 5 to 10, and 2 hours a week after. | P0 | Week 0 |
| B2 | **Tree design session** | A working session to agree the levels of the dish tree (for example category, family, dish, variant) and review the top branches. | P1 | Week 2 |
| B3 | **Dish tagging review** | Review a spreadsheet of proposed tags for each dish: diet, allergens, season, prep time, colour, gravy or dry, spice level, cooking method, batch limit. I will prefill most of it from rules. | P1 | Weeks 2 to 4 |
| B4 | **Name merge review** | Approve or reject proposed merges of dish names that differ in spelling or wording. Each approval is remembered for later imports. Names that match nothing are mapped to a dish or added as a new one. | P1 | Weeks 2 to 4 |
| B4a | **Starter library review** | Review the library built from the cleaned Madras catalogue: remove dishes that only suit one caterer, check the cuisine and region tags, and approve default costs by category. | P1 | Weeks 3 to 4 |
| B5 | **Layout for each event type** | For each of the 18 event types: which courses appear and how many dishes in each, and how that changes for each of the 6 service styles. A short interview per type is enough. | P1 | Weeks 4 to 6 |
| B6 | **Balance rules in the chef's words** | How you judge a balanced menu: gravy bases, colours, dry versus gravy, spice, cooking methods. Examples of a good menu and a bad menu help most. | P1 | Week 6 |
| B7 | **Sign-off on each template** | Review and approve the generated layout for every event type. | P1 | Weeks 6 to 7 |
| B8 | **Pilot reviews** | Review menus the engine produces on real events and record swaps and reasons. | P1 | Weeks 13 to 14 |

---

## C. Decisions only you can make

| # | Question | Why it matters | Priority | Needed by |
|---|---|---|---|---|
| C1 | ~~Meaning of "every menu is unique"~~ **Answered:** dishes repeat across menus, and each dish has one unique name per caterer. | Shapes the menu tables. | Done | |
| C2 | ~~Empty list or starter library for new caterers~~ **Answered:** every caterer gets a starter library. | | Done | |
| C2a | **Who owns the starter library, and may the Madras dishes be shared with other caterers?** Written agreement is the safe route. | The library is copied to every new caterer. | P0 | Week 1 |
| C2b | **How big should the starter library be, and for which cuisines and regions?** For example: roughly how many dishes, and North Indian, South Indian, Indo-Chinese and so on. Should a caterer pick which groups to copy? | Sets how much curation the chef has to do. | P1 | Week 2 |
| C2c | **Should library updates reach caterers who already copied it?** My suggestion: only as an optional import of new dishes, never overwriting a caterer's edits. | Decides how versions are handled. | P2 | Week 8 |
| C3 | **Which caterers besides Madras join the pilot?** | Decides how much per-caterer data and onboarding to prepare. | P1 | Week 2 |
| C4 | **Who can edit engine settings in the Settings tab?** Any vendor user, or a narrower role? | Settings change how menus are scored. | P2 | Week 10 |
| C5 | **Name for the engine service** (and for the product if it differs from the current one). | Needed for the repo, the Cloud Run service and the database. | P1 | Week 0 |
| C6 | **Who signs off acceptance** (the five targets in the plan, plus the added ones)? | Defines "done" for the pilot. | P1 | Week 4 |
| C7 | **Pilot size and dates:** 10 to 20 real events, running alongside the manual process. Which events, and who agrees to compare? | The pilot needs real dates to schedule around. | P1 | Week 8 |

---

## D. Access and accounts

| # | Need | Detail | Priority | Needed by |
|---|---|---|---|---|
| D1 | **Google Cloud project access** | Permission to create a Cloud Run service, a Cloud SQL database, and secrets for the new service. Tell me the project and billing owner. | P0 | Week 1 |
| D2 | **Code repository** | Where the new repo should live (which organization or account) and who should have access. | P0 | Week 0 |
| D3 | **Embedding service account** | Credentials for a hosted embedding service for production, or approval to use the one already listed in the project's dependencies. | P1 | Week 2 |
| D4 | **Frontend access** | Confirmation that I can add a planner screen and a section in the Settings tab of the existing Next.js app. | P1 | Week 8 |

---

## E. Suggested first week

1. Answer C2a and C5 and name the chef (B1).
2. Share A2, then start collecting A1 from every source (paper menus first, since photographing and typing them takes longest).
3. Provide D1 and D2 so the service can be set up.
4. Share A4 and A5 so the existing dishes can be moved.
