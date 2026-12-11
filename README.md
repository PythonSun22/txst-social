# TXST Lynx

A Texas State University-focused social networking web application built with a Next.js frontend, FastAPI backend, and PostgreSQL database hosted through Supabase.

For independent feature-branch testing, follow the
[local development guide](docs/local-development.md). It covers local Supabase,
test accounts, migrations, and the team's two-approval merge workflow.

## Current Stack

### Frontend

- Next.js
- React
- TypeScript
- Tailwind CSS
- ESLint

### Backend

- Python
- FastAPI
- SQLAlchemy
- psycopg
- python-dotenv
- uv

### Database / Services

- PostgreSQL
- Supabase
  - Hosted PostgreSQL
  - Database migrations
  - Authentication foundation: existing-account sign-in and backend identity
  - Private image storage through the `/upload-test` pipeline

### Planned

- Supabase signup and account recovery UI
- GSAP for motion and scroll effects
- Three.js
- React Three Fiber
- Drei

## Project Structure

```text
txst-social/
├── frontend/
│   └── src/
│       ├── app/                   # Next.js pages and layouts
│       ├── components/            # auth, comments, communities, images,
│       │                         # layout, posts, profiles, ui
│       └── lib/                   # api.ts (shared HTTP), profiles.ts,
│                                 # posts.ts, comments.ts, images/
├── backend/
│   ├── main.py                    # FastAPI assembly and worker startup
│   ├── auth.py                    # Shared authentication dependencies
│   ├── database.py                # Engine and database sessions
│   ├── models.py                  # SQLAlchemy models mirror migrations
│   ├── health_schemas.py          # Health response contracts
│   ├── comments/                  # routes.py, schemas.py
│   ├── profiles/                  # routes.py, schemas.py
│   ├── posts/                     # routes.py, schemas.py
│   ├── images/                    # routes.py, schemas.py, processing.py,
│   │                             # worker.py, storage.py, worker_storage.py
│   ├── moderation/                # client.py, context.py, worker.py, evaluate.py
│   ├── user_social.py              # Student search, public profiles and follows
│   ├── tests/
│   ├── scripts/
│   ├── evals/
│   ├── .env.example
│   ├── pyproject.toml
│   └── uv.lock
├── supabase/
│   ├── config.toml
│   └── migrations/                # Version-controlled SQL migrations
└── docs/
```

## Prerequisites

Each developer should have the following installed:

- Git
- Node.js
- npm
- Python
- uv
- VS Code or another editor

Developers working with database migrations should also install:

- Supabase CLI

Frontend dependency versions are managed by:

```text
frontend/package.json
frontend/package-lock.json
```

Backend dependency versions are managed by:

```text
backend/pyproject.toml
backend/uv.lock
```

Do not install project dependencies globally.

## Clone the Repository

Clone the repository only once.

Afterward, use Git pull to retrieve updates:

## Frontend Setup

From the project root:

```bash
cd frontend
npm install
npm run dev
```

The frontend should run at:

```text
http://localhost:3000
```

For normal development after dependencies are installed:

```bash
cd frontend
npm run dev
```

Run `npm install` again after pulling if frontend dependencies have changed.

## Backend Setup

Open a second terminal and, from the project root:

```bash
cd backend
uv sync
```

`uv sync` installs the backend dependencies recorded in `pyproject.toml` and `uv.lock`.

Developers should not run `uv add` unless intentionally adding a new dependency to the project.

Current backend database dependencies include:

- SQLAlchemy
- psycopg
- python-dotenv

## Backend Environment Setup

The backend requires a PostgreSQL connection string.

From the `backend` directory:

```bash
cp .env.example .env
```

The local `.env` file requires:

```env
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/postgres
```

The project currently uses the Supabase PostgreSQL Session Pooler.

Obtain the real database connection information privately from a team member with access to the Supabase project.

Never commit the real `.env` file.
```

## Run the Backend

From the `backend` directory:

```bash
uv run fastapi dev main.py
```

The backend should run at:

```text
http://127.0.0.1:8000
```

FastAPI development documentation is available at:

```text
http://127.0.0.1:8000/docs
```

## Current API Endpoints

### Authentication foundation (FR-01, FR-02, FR-96)

Copy `frontend/.env.example` to `frontend/.env.local`, and add the new entries
from `backend/.env.example` to your backend `.env`. Use the same Supabase project
for both apps and `DATABASE_URL`. Only a **publishable key** (or legacy anon key)
belongs in these Auth settings; never put a service-role or secret key in a
`NEXT_PUBLIC_` variable. Restart the frontend after changing its environment.

Open `/login` and sign in with an existing Texas State email/password account.
The login page uses its own account branding and does not show the site navigation
header; other pages retain that header. Successful sign-in or email-code
confirmation opens the University feed at `/` for completed profiles. Newly confirmed
accounts open `/choose-username` first (FR-06). They must choose a unique public
`@username` there; the random handle assigned at signup is only provisional.
After saving, `/choose-college` uses the same background for a separate college
and major form, including a student level dropdown (freshman through graduate).
Majors are filtered by college using the existing active catalog;
only colleges with catalog majors appear in this signup form. Saving through
`POST /auth/me/academics` sets all three profile fields and follows the selected college
in one transaction, then opens `/profile`. All three selections remain editable there;
later edits do not change memberships automatically. The ordinary profile editor
cannot change the username. Sign-in resumes the first unfinished setup step.
Apply `20261103000000_private_signup_usernames.sql`, the starter-spaces migration,
and `20261105010000_academic_onboarding.sql` to the local stack before testing new
signups. The academic migration marks existing accounts that already chose a
username as complete; new accounts must finish both steps. Shared migration
deployment requires review and coordination.
Supabase's browser SDK manages session persistence and refresh. Passwords go
directly to Supabase Auth. The browser uses Supabase for Auth and authenticated image
transfers; application records continue through FastAPI. Account creation and
email-code confirmation are available on `/login`; password-reset UI is not
part of this foundation stage.

`GET /auth/me` accepts `Authorization: Bearer <access token>`. FastAPI asks the
configured project's `/auth/v1/user` endpoint to validate the token and uses
the returned UUID to load `profiles`. Its response includes public profile
fields plus `email_verified`; it never accepts an author ID from the client.
Missing/invalid tokens return 401, disallowed accounts return 403, and Auth
configuration/service failures return 503. Unverified active users can inspect
their identity, but `require_verified_profile` rejects them for writes.
Post and like routes additionally check space-specific bans.

Public student discovery uses `GET /profiles/search?q=...` and
`GET /profiles/{id}`. The profile page links its follower/following lists to
`GET /profiles/{id}/followers` and `/following`. Verified active students can
follow with `PUT /profiles/{id}/follow`; `DELETE` on that route unfollows.
`GET /posts/user/{author_id}` supplies approved public posts for the profile.
Search and profile reads expose public profile fields only. University post author
names link to these profile pages. The top-bar search opens `/search`, where typing
searches students, colleges and community spaces together. Its dropdown defaults
to **All** and can restrict results to **Students**, **Colleges** or **Spaces**.
Queries update after a short typing delay or immediately on submission; changing
category reruns the current query. Space matches use `GET /spaces?q=&kind=` to
search active names and slugs, excluding descriptions; student matches use the existing
profile search. Each category returns up to 25 results, keeps its existing links,
and reports failures without hiding successful results from other categories.

`/profile` and `/profile/{id}` share `ProfileContainer` and `ProfileView`, so both
use the same banner, avatar, gold accents, metadata, post sorting and joined-space
layout. Own profiles retain editing, sign-out and private image-processing notices;
other profiles show follow controls and approved public posts. Public avatar/banner
previews use the existing published-preview route, including the expanded avatar
viewer. Counts use the same backend queries for both views. Empty-state text changes
between you/your and they/their. No profile URLs or search behavior change.

The existing backend database connection must be authorized to read profiles.
It is a trusted server connection: passing a bearer token to FastAPI does not
change its SQL role or set `auth.uid()`. Application authorization is enforced
explicitly. No browser profile-read policy is added here.
The migrations' signup trigger must have created the account's profile; the API
does not create missing profiles or write mirrored email/verification fields.

`FRONTEND_ORIGINS` is a comma-separated allowlist for browser API requests and
defaults to the two local development origins in `.env.example`.

`DELETE /posts/{post_id}` lets a verified author soft-delete their own post.
It accepts the same bearer token, returns `204 No Content` on success, and
sets `deleted_at` while retaining the row in the database. Other users' posts
and already-deleted posts return `404`.

Run the isolated backend tests from `backend/`:

```bash
uv run python -m unittest discover -s tests -v
```

These tests mock Supabase Auth and database access. For a live smoke test, create
a new account, confirm its email, choose a unique username on the dedicated
page, then select college, major and student level on `/choose-college`. Check that
`/profile` opens with all three selections and its college appears in joined spaces.
Existing completed accounts still open University.
Persistent posts, images and likes are described below.

### Image upload test (FR-02, FR-32, FR-90)

The current image pipeline generates compressed WebP versions: post preview +
expanded, avatar small + large, and one banner. Profile replacements require
screening before activation. Read [image processing and compression settings](docs/image-processing.md)
for migration/setup steps, original cleanup, current limitations and browser checks.
`backend/images/processing.py` contains all version dimensions and quality settings.
Apply `20261022072231_image_variants.sql`, run `uv sync`, and enable both
`IMAGE_PROCESSING_ENABLED=true` and `MODERATION_ENABLED=true` with backend Storage
and OpenAI credentials before testing the full workflow. Shared deployment remains
subject to review; no shared migrations were applied for this change.


Open `/upload-test` from the **Upload test** navigation link. The page accepts
one JPEG, PNG, or WebP up to 10 MB (10,000,000 bytes), displays its dimensions
and aspect ratio, and enables upload for verified students when validation passes.
Every selection is compressed before transfer to at most 2 MB; post/banner aspect
ratios are preserved and avatars use a square crop. The untouched original stays local.
The browser editor supports drag cropping, ratio presets and proportional resizing.
**Save changes** revalidates the edited file; **Discard changes** keeps the current
selection. Submit uploads the chosen version as a new private asset.

Before testing this checkout, stop the backend and apply local migrations with
`supabase migration up --local`, then restart both apps. Apply all migrations
through `20261023010000_preserve_recoverable_images.sql`. Authenticated reservations
expire after 15 minutes; successfully processed inputs can be cleaned after stored
versions are confirmed. Recoverable service failures preserve their inputs, and
legacy signed uploads retain their old expiry protection. Shared deployment still
follows the review/migration workflow. Browser targets are in
`frontend/src/lib/images/image-prepare.ts`; final variants are configured in
`backend/images/processing.py`.

The original migration, `20260924191615_image_upload_pipeline.sql`, creates
`image_uploads`, the private `post-images` bucket, and ownership policies.
Apply every subsequent migration as well. Use the same Supabase
project in both `.env` files and `DATABASE_URL`; uploads use the caller's JWT.
The separate moderation worker requires a backend-only Storage secret for
pending images; see [moderation setup](docs/moderation.md).

The pipeline exposes `GET /images/policy`, `POST /images`,
`POST /images/{id}/complete`, `GET /images`, and `GET /images/{id}/preview`.
Image bytes go directly from browser to Storage. PostgreSQL stores metadata;
completed uploads are private and do not create or approve posts.

See [Image upload pipeline](docs/image-uploads.md) for architecture, manual
checks, limits, cleanup considerations and reusable modules.

### Posts and likes (FR-30/31/32/50/51/60/90)

`/submit` saves a title with text, up to four ordered images, or both. Image uploads
share an account limit of 10 per rolling minute and 40 per rolling hour across
posts, profile photos and banners, with a shared 50 MB storage budget and at most
10 unfinished uploads/jobs. Unused images are permanently removed after reference
checks and retention periods; see [upload limits](docs/image-uploads.md#shared-account-upload-limits-fr-32). The same
browser image editor used by `/upload-test` is embedded in the form. The University
feed defaults to General alone, newest first, with Hot and Top sorting and cursor
pagination. Customize your feed offers checkboxes grouped as Spaces (General
plus followed communities) and Colleges (the main college and followed colleges). Apply combines the
selected sources; Reset to General restores General alone. Selections are
page-local and reset on refresh or account change. General is always selectable
without a follow row. `GET /posts?spaces=general&spaces=gaming&sort=hot` reads a
combined feed; selections other than General and the main college must be followed by the caller. No new
migration is required. Mock posts are removed.
Signed-in verified students can like a post and click again to remove the like.
Both post and like state survive refresh.

New posts are **pending and visible only to their author** until moderation
approves them. The University worker now screens title/body and images automatically:
any flag blocks; failures stay pending, with 3 total attempts by default.
After exhaustion the author sees a failure message; no human review is required.
Apply `20260926000000_automatic_post_moderation.sql` through the normal migration
workflow and configure `OPENAI_API_KEY` plus a backend-only `SUPABASE_SECRET_KEY`
for image screening. The worker is disabled by default; enable it with
`MODERATION_ENABLED=true` only after the migration is applied to the configured
database. See [moderation setup and tests](docs/moderation.md).

The API exposes `POST /posts`, `GET /posts`, `DELETE /posts/{post_id}`,
`GET /posts/{id}/media/{position}/preview`, and `PUT` / `DELETE /posts/{id}/like`.
See [Posts and reusable images](docs/posts-and-media.md) for architecture,
contracts, retry behavior, database checks and browser acceptance steps.

Apply `20260924205639_persistent_posts_and_likes.sql` with the normal migration
workflow for a new environment. It adds `post_media`, replaces `posts.image_key`,
and routes post-like writes through FastAPI. The shared development database
already has this and the branding migration under the explicitly authorized
2026-09-24 exception; the two-approval merge rule still applies.

### Spaces and persistent follows (FR-24, FR-70–73)

The left sidebar appears on University and post-search results; individual college
and space pages do not show it. The feed keeps its centered 48rem maximum width,
with the sidebar in a separate left column. **Your Spaces** appears above
**Suggested Spaces**, with up to five joined community rows visible before scrolling. A matching
right sidebar highlights the profile's main college with a large icon and serif
name; other followed colleges appear below in a smaller scrollable list. College
icons are shared with `/colleges` and college follow controls. Both sidebars
collapse above the feed below 1280px. `/spaces` shows **General spaces**
as two horizontally scrolling rows of narrower cards with icons, titles,
descriptions and follow controls. Arrow buttons scroll both rows and disable at
the ends; touch and keyboard scrolling are also supported. **User Spaces** below
it uses the same reusable component for student-created communities and shows
an empty table state until records exist. `is_seeded` separates the two groups.
**Create Space** opens `/spaces/create`. Verified students can enter a name,
unique URL handle, description, optional rules and an optional photo. Upload the
photo and wait for screening before creating the space, or use the default paw.
The creator automatically follows the space and becomes its first moderator;
the space opens its existing feed and appears in search, User Spaces, joined
profile spaces and the sidebar. Moderator/owner management controls are future work.
Colleges remain under
`/colleges`. Membership persists in `follows` under the signed-in profile and is
displayed on own and public profile pages. Follow/unfollow controls update the
shared state after the backend confirms the write.

Apply `20261105000000_starter_spaces.sql` locally. It seeds Study Groups, Campus
Events, Gaming, Art, San Marcos Life, Technology, Cooking and Sports.
Apply `20261105020000_music_space.sql` for Music, the ninth starter space.
Apply `20261105030000_pets_space.sql` for Pets, the tenth starter space.
Apply `20261105040000_user_space_icons.sql` before using creation/photos. Icons
reuse the avatar compression and moderation pipeline, including account storage
and upload limits. Only approved creator-owned uploads may become space icons.
Image workers must be running to approve a newly uploaded photo. The migration
also extends public variant access and protects active icons from cleanup.
This migration is applied locally; shared deployment remains pending review.
Built-in communities are explicitly marked `is_seeded`; student-created communities still
require a creator. No fake user accounts are added. Shared deployment follows
the usual review process.

Read metadata through `GET /spaces`, `GET /spaces/{slug}` and
`GET /profiles/{id}/spaces`. `PUT /spaces/{slug}/follow` requires a verified active
account; `DELETE` on that route unfollows for the active caller. Counts are
maintained by database triggers, and browser writes to `follows` are disabled.
General remains its own destination and is not followable. Community posts use
the existing automatic screening rules; new posts remain private until approved.

### Notifications (FR-40, FR-41, FR-50, FR-51, FR-70)

The bell immediately left of the account button opens the private inbox.
Students get alerts when another student follows them or likes or comments on
their posts. The first three likes and first three comments per post appear
individually. Later activity bundles by post, action and UTC hour, with distinct
students counted in messages like “Maya and 8 others liked your post.” The
unread count refreshes every 30 seconds while the tab is visible and immediately
when the inbox opens. Opening an alert marks it read and opens the post,
comments section, or follower profile. **Mark all as read** clears the badge.

| Endpoint | Behavior |
|---|---|
| `GET /notifications` | Returns the latest 30 entries and total unread entry count for the signed-in student. |
| `PATCH /notifications/{event_id}/read` | Marks the displayed entry read through the indicated event. |
| `PATCH /notifications/read` | Marks the signed-in student's inbox as read. |

Apply `20261203000000_notifications.sql` to the development database before
testing. The database records activity from that point forward. Self-activity
is skipped, and undone likes or follows and hidden or deleted content are
excluded from the inbox.

### Search (FR-80, FR-66)

`GET /search/posts?q=<text>&cursor=&limit=` matches partial text in post
**titles** across every space, newest first, with no migration. A title matches
when either every typed word starts a word in it ("calc tut" finds "Calculus
tutoring", using the existing `posts.search_vector` index and stemming), or it
contains the typed text anywhere (`ILIKE`, so "ulus" also finds it). Only
letters and digits reach the word index, and `%`/`_` are matched literally, so
no input causes an error. The substring part scans titles; a `pg_trgm` index
(a migration) is the upgrade path if that becomes slow. Typos are not matched.
Visibility is the same as the feed: approved posts, plus the caller's own
pending posts. The response is the feed's `{ items, next_cursor }` shape.

A search box above the University feed opens `/search/posts?q=…` (`/search` searches students, colleges and spaces); an empty search clears results. Post bodies, space names, comments,
typo tolerance and relevance ranking are not supported yet; see `docs/PLAN.md`.

### Reports and appeals (FR-93, FR-96, FR-97, FR-98)

- `POST /posts/{id}/report` with body `{reason, detail?}` reports an approved
  post by someone else, once per student, and queues an automated re-screen.
  The reason is one of spam, harassment, hate, violence, sexual_content,
  misinformation or other.
- `GET /reports/mine` lists your reports, their outcomes, your removed posts
  and your appeals. `POST /posts/{id}/appeal` with body `{message}` appeals
  once.
- Site admins only (`profiles.is_admin`; 404 for everyone else):
  `GET /admin/appeals?status=open|decided`, and
  `POST /admin/appeals/{id}/decision` with body
  `{decision: "uphold"|"overturn", note?}`.

The pages are `/reports` and `/admin/appeals`. Apply
`20261130000000_post_reports_and_appeals.sql` first. Re-screens run in the
moderation worker (`MODERATION_ENABLED`). See `docs/moderation.md`.

### Health Check

```text
GET /health
```

URL:

```text
http://127.0.0.1:8000/health
```

Expected response:

```json
{
  "status": "ok"
}
```

This confirms that FastAPI is running.

### Database Health Check

```text
GET /db-health
```

URL:

```text
http://127.0.0.1:8000/db-health
```

Example response:

```json
{
  "database": "connected",
  "profile_count": 0
}
```

This confirms that FastAPI can communicate with PostgreSQL.

### Profiles

```text
GET /profiles
```

URL:

```text
http://127.0.0.1:8000/profiles
```

This retrieves profiles from PostgreSQL through the SQLAlchemy `Profile` model.

Authenticated profile reads and edits use `GET` and `PATCH /auth/me`. Public
profile lookup and student follow/search routes are described in the
authentication section above.

```json
[]
```

## Database

PostgreSQL is hosted through Supabase.

The current architecture is:

```text
Browser
   ↓
Next.js / React / TypeScript
   ↓ HTTP / JSON
FastAPI / Python
   ↓
SQLAlchemy
   ↓
psycopg
   ↓
Supabase PostgreSQL
```

Application database access should go through FastAPI rather than directly from the frontend.

### Current Schema

The current application database contains:

```text
public.profiles
```

Supabase provides its own authentication table:

```text
auth.users
```

The relationship is:

```text
auth.users
    │
    │ id
    ▼
public.profiles
```

The same UUID will identify the authenticated Supabase account and the user's TXST Lynx profile.

Current profile fields include:

- id
- username
- display_name
- bio
- college
- major
- profile_image_url
- created_at
- updated_at

## Supabase CLI Setup

Developers making database schema changes should log into Supabase:

```bash
supabase login
```

Then link the local repository to the TXST Lynx Supabase project:

```bash
supabase link --project-ref owanzsbfjzogitabmydg
```

This generally only needs to be done once per local setup.

## Database Migrations

Database schema changes should be stored as migration files under:

```text
supabase/migrations/
```

Create a migration:

```bash
supabase migration new migration_name
```

Example:

```bash
supabase migration new add_posts
```

Preview the migration before applying it:

```bash
supabase db push --dry-run
```

Apply migrations:

```bash
supabase db push
```

Migration files should be committed to Git so database changes remain version-controlled.

## Backend Organization

### `database.py`

Handles:

- Loading `DATABASE_URL`
- Connecting SQLAlchemy to PostgreSQL
- Creating database sessions
- Providing `get_db()` to FastAPI endpoints

### `models.py`

Contains SQLAlchemy models that map PostgreSQL tables to Python classes.

Current model:

```text
Profile ↔ public.profiles
```

### `profiles/schemas.py`

Contains Pydantic models that define the profile JSON FastAPI accepts and returns.

Current schemas include:

```text
ProfileCreate
ProfileResponse
```

### `main.py`

Assembles the FastAPI application, middleware and feature routers. Profile routes
live in `profiles/routes.py`; image routes live in `images/routes.py`; post routes
live in `posts/routes.py`. Each feature keeps its request/response contracts in
its own `schemas.py`. The frontend shares HTTP/session handling in `lib/api.ts`
and keeps profile contracts and requests in `lib/profiles.ts`. Student search,
public profiles and follows are registered from `user_social.py`.

## Current Development Pipeline

The following connections are currently working:

```text
Next.js
   ↓
FastAPI
   ↓
SQLAlchemy
   ↓
PostgreSQL
```

Completed:

- Next.js frontend runs locally
- FastAPI backend runs locally
- Frontend successfully calls FastAPI
- Supabase PostgreSQL database configured
- Supabase migration workflow configured
- Initial `profiles` table created
- FastAPI connected to PostgreSQL
- SQLAlchemy configured
- Database sessions configured
- SQLAlchemy `Profile` model created
- Pydantic profile schemas created
- `/db-health` verifies PostgreSQL connectivity
- `/profiles` reads profile data from PostgreSQL

## Next Milestone

The next major milestone is authentication and the complete profile pipeline:

```text
Next.js
   ↓
Supabase Auth
   ↓
Access Token
   ↓
FastAPI verifies user
   ↓
Profile API
   ↓
SQLAlchemy
   ↓
PostgreSQL
   ↓
FastAPI Response
   ↓
Next.js Profile Page
```

Planned profile endpoints include:

```text
POST  /profiles/me
GET   /profiles/me
PATCH /profiles/me
```

Remaining profile-pipeline work includes:

- Supabase authentication
- FastAPI token verification
- Authenticated profile creation
- Authenticated profile retrieval/editing
- Next.js profile API integration
- CORS configuration if required

## Development Workflow

Keep the frontend and backend running in separate terminals.

Use the following Git workflow:

```text
feature branch
      ↓
Pull Request
      ↓
dev
      ↓
stable milestone
      ↓
main
```

Do not work directly on `main`.

Before starting a new feature:

```bash
git checkout dev
git pull
git checkout -b feature/example-feature
```

After making changes:

```bash
git add .
git commit -m "Describe the change"
git push -u origin feature/example-feature
```

Then open a pull request targeting `dev`.

## Dependency Workflow

If a new frontend dependency is intentionally added:

```bash
npm install package-name
```

This updates `package.json` and `package-lock.json`.

Other developers only need:

```bash
npm install
```

If a new backend dependency is intentionally added:

```bash
uv add package-name
```

This updates `pyproject.toml` and `uv.lock`.

Other developers only need:

```bash
uv sync
```

## Files That Should Not Be Committed

The repository `.gitignore` excludes local/generated files such as:

```text
frontend/node_modules/
frontend/.next/
backend/.venv/
.env files
Python cache files
.DS_Store
local editor configuration
```

Never commit:

- Passwords
- API secrets
- Database credentials
- Private environment variables

Use `.env.example` to document required environment variable names without including real secret values.

## Current Milestone

The initial application and database foundations are complete:

- Next.js frontend works
- FastAPI backend works
- Frontend and backend communicate
- PostgreSQL is hosted through Supabase
- FastAPI and PostgreSQL communicate through SQLAlchemy
- Initial profile database model is implemented
- Profile data can be retrieved through FastAPI
- Database migrations are version-controlled

The next major milestone is Supabase authentication and the authenticated user-profile pipeline.

### Recovering from image/worker service failures

Before using this checkout, stop old backend workers and apply
`20261023010000_preserve_recoverable_images.sql` to local Supabase with
`supabase migration up --local`. Coordinate shared deployment after review.
The migration adds `recovery_required` and a Storage source-deletion guard.

Credential failures pause image and post workers in the affected backend process.
Fix credentials privately and fully restart. Signed-in operators can inspect
`GET /workers/status` (process-local, not cluster-wide). Use one designated worker
backend for shared testing. A healthy API alone does not prove workers are running.

Recoverable image inputs survive exhausted service retries and continue counting
toward quota. Retry through the post/profile UI or `/upload-test`; APIs are
`POST /images/{id}/retry` and `POST /posts/{id}/retry-screening`. Both require a
verified owner. Retry cannot bypass moderation or recreate missing source bytes.
`DELETE /images/{id}` explicitly abandons an unused asset; active references and
leases prevent unsafe discard. No automatic retention deadline is imposed on
recoverable failures. See `docs/image-processing.md` for the failure test matrix.
