# CLAUDE.md — TXST Lynx

This file is loaded automatically by Claude Code for every teammate. It is the
Claude-specific layer on top of the project's shared assistant brief.

## Read this first

**`AGENTS.md` at the repo root is the canonical context** — what the product is,
the settled rules, the data model, the open decisions, and the mistakes a fresh
model reliably makes here. It is imported below so it is always in context.

@AGENTS.md

When `AGENTS.md` and this file disagree, `AGENTS.md` wins on *product and data*;
this file wins on *how to work in the repo with Claude Code*.

For anything about the database, read
`supabase/migrations/20260910200000_lynx_core.sql` before answering — it explains
its own reasoning at length. `README.md` has setup, commands, and endpoints.
`docs/documentation.md` is the team's documentation standard.

## Planning

Per team + global convention, non-trivial work should be captured as an ordered
step list with explicit constraints and non-goals in `docs/PLAN.md` before code
is written. If it is missing when a real feature starts, offer to create it
first. Cite `FR-` requirement numbers (listed at the top of the core migration)
in the plan, commits, and status notes.

## Running the app

Frontend and backend run in separate terminals.

```bash
# frontend  → http://localhost:3000
cd frontend && npm install && npm run dev

# backend   → http://127.0.0.1:8000  (interactive API docs at /docs)
cd backend && uv sync && uv run fastapi dev main.py
```

Backend needs `backend/.env` with `DATABASE_URL` (copy `backend/.env.example`;
get the real value privately from a teammate, never commit it).
Lint the frontend with `npm run lint` before a PR.

## Working agreements in this repo

- **Branches** — never commit to `main`. Feature branches come off `dev` and
  return via PR. `git checkout dev && git pull && git checkout -b feature/<name>`.
- **Schema changes are migrations**, committed to git — never click in the
  Supabase dashboard. `supabase migration new <name>`, preview with
  `supabase db push --dry-run`, then `supabase db push`.
- **`backend/models.py` mirrors the migrations by hand.** Change one, change the
  other in the same commit. There is no autogeneration.
- **Respect open decisions.** If an answer depends on `[D-4]` (classifier
  timeout) or `[D-5]` (colleges vs. departments), say so — don't silently pick.
- **RLS is on for every table.** A query that mysteriously returns nothing is an
  RLS policy gap before it is a bug in the query.
- **Match the existing style** — SQLAlchemy 2 `Mapped[...]` / `mapped_column`,
  Pydantic v2 `ConfigDict(from_attributes=True)`, explicit `select(...)`,
  endpoints take `db: Session = Depends(get_db)`. Comment *why*, not *what*
  (see `docs/documentation.md` §5).
- **Docs are part of feature completion** — TSDoc / docstrings / FastAPI
  descriptions and any affected file in `docs/` update in the same PR.
- **Prefer the boring solution.** Five people learning this stack, fixed
  deadline. Build only what the current sprint needs (see
  `docs/Two_Week_Sprint_Timeline.md`).
- Don't restructure the repo or change the git workflow without team agreement.
- The official site name is **TXST Lynx**. Keep the repository name `txst-social`.
- Every merge requires **two approvals**. Test migrations locally first; see
  `docs/local-development.md` and the recorded deployment exceptions in AGENTS.md.
- Preserve image-module independence; read `docs/posts-and-media.md` before
  changing post composition, uploads or likes.


## Keeping context current

**When an important feature lands** (a new endpoint group, a model, an auth
flow, a data-model migration, a frontend page wired to the API), in the same
change:

- Update `AGENTS.md` — §7 "Where the project is", the data-model section if
  tables changed, and move any resolved item out of §6 "Open decisions".
- Update **Project status** below.
- Keep edits tight. Git history is the changelog; these files are a map.

A stale context file is worse than none, because it is believed.

## Project status

_Claude keeps this current — see above._

**Working today:** health/profiles, Supabase existing-account login and identity,
private image uploads with browser crop/resize, persistent General text/image/mixed
posts, chronological cursor feed and authenticated persistent post likes/unlikes.
Successful login and email-code confirmation open the University feed; authenticated
visitors to `/login` are redirected there (FR-01/02).
After the private-username migration, newly confirmed accounts open a dedicated
`/choose-username` page, then `/profile` after making their one permanent choice.
The ordinary profile editor cannot change usernames (FR-06).
College pages (`/colleges`, `/colleges/[slug]`) read per-college feeds via
`GET /posts?space=<slug>`; students can post into a college (`/submit?space=<slug>`),
and the moderation worker screens General and college posts.
University moderation screens text/images in an opt-in background worker (FR-90–92).
Image attachments are screened separately with the title/body; all must pass
for publication, and the first flag blocks the whole post. Individual checks
are retained by attachment position in the existing JSON audit.
Posts start private/pending, then approve or block automatically; failed screening
retries with a persisted limit and an author-facing exhaustion notice. Threaded
comments and comment likes work and publish unscreened. Post reports, automated
re-screening and admin-decided appeals are on `feature/report` (FR-93/96–98);
comment and account reports remain schema only. Basic post-title search (`GET /search/posts`, page `/search/posts`, FR-80) is on
`feature/search`. Apply the new moderation migration and configure
the backend Storage secret and explicitly enable the worker before use; no
shared deployment has occurred. See
`docs/moderation.md` and `docs/posts-and-media.md`.

The navigation bell shows student follows, post likes and post comments
(FR-40/41/50/51/70). The first three likes and comments appear individually
per post, with later activity bundled by action and hour. The notification
migration adds private event storage and read state. Its version is
`20261203000000_notifications.sql`, resolving the collision with post reports.

An experimental, disabled-by-default local text recheck can clear a lower-score
`violence` flag alone, or a paired `violence`/`harassment` flag only when a
second structured decision identifies a past incident or ordinary animal
context. Image screening
and the default any-flag policy are unchanged; contextual failures stay pending.

**Current sprint:** Sprint 2 (Sep 14–27) — first full-stack vertical slice.
Registration/recovery UI, reports and subcommunity moderation remain future work.

## Team

Individual work notes below may describe earlier UI milestones. The current
implementation is recorded in **Project status** above and `docs/posts-and-media.md`.

Each teammate has a subsection: what they're working on now, which files/areas
are theirs at the moment, and anything Claude should remember when helping them.

**At the end of a working session, identify who you helped:**

```bash
git config user.email
```

Match it below and update **only that person's** subsection — refresh their
current focus, clear stale "working on" notes when a feature lands, add useful
context for next time. No match → add a new subsection (name from
`git config user.name`). Never edit another teammate's subsection.

### Sachin Pandey — xachin300@gmail.com

- **Working on:** basic post search on `feature/search` (FR-80) — endpoint,
  `/search/posts` page and a `PostSearch` box above the University feed; pushed, PR into
  `dev` pending. The navbar is reserved for a later site-wide search. Also repo tooling
  and assistant context (`CLAUDE.md`, `AGENTS.md`).
- **Notes for Claude:** a teammate owns the colleges/spaces work — don't touch
  space feeds or college pages. Search follow-ups (bodies need a migration,
  space names wait on colleges) are listed as non-goals in `docs/PLAN.md`.

### Daniel Pelley — daniel.pelley@outlook.com

- **Working on:** college-scoped post search on `feature/college-search` (FR-80/13;
  pushed, PR into `dev` pending) and post reports + appeals on `feature/report`
  (FR-93/96–98). The reports feature extracts `screen()`/`attachment_status()`
  in `moderation/worker.py`, so let Misan know. Its DB tests ran against a
  throwaway Docker Postgres; there has been no browser run on local Supabase yet.
  Final project report (PDF + presentation) is due next.
- **Notes for Claude:** learning the stack (Java/C++ background). Wants concise
  numbered steps: name the file, one-line why, then the code. He writes the code;
  Claude reviews. Personal learning log is in `LEARNING.md` one level above the repo.
  The Figma mockup is Reddit-shaped (downvotes, Rising, flair, Save); use it for
  the look only, never for product rules.

### Misan Parajuli — bgg66@txstate.edu

- **Current focus:** in-app notifications for student follows, post likes and post comments (FR-40/41/50/51/70).
- **Latest session:** renamed the notification migration to `20261203000000_notifications.sql` to resolve the version collision after merging with post reports. Updated references and verified unique migration versions and identical SQL contents. Shared deployment is pending.
- **Session context:** no staffed platform admin or human-review dependency. The worker screens text/images oldest first; default policy blocks any flag, while an experimental backend setting rechecks lone lower-score text `violence` or a low-score `violence`/`harassment` pair when context identifies a past incident or ordinary animal context. The current local violence ceiling is 0.7; the harassment ceiling is 0.65. Failures remain pending with 3 total attempts by default (30s/120s delays). State and audits persist; pending cards poll for results. The earlier lone-violence synthetic trial reduced false blocks from 6 to 0 across 20 harmless examples while both rules blocked 20 harmful examples; this does not evaluate the newer combined-flag or animal rule or establish production safety. The ignored local backend `.env` has the option enabled against loopback Supabase, and a fresh post is required because blocked posts are not reprocessed. Local signed image URLs caused OpenAI HTTP 400; a one-off Base64 data-URL test succeeded, but the temporary Python adapter was reverted at the user's request. The new migration is not applied to the shared database; pending images require a backend Storage secret. Setup and report safeguards are in `docs/moderation.md`.
