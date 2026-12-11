# TXST Lynx — project foundation

**What this file is.** Everything an outsider needs to be useful on this project
in one place. It is written for AI assistants — ChatGPT, Claude, Copilot, Cursor,
Gemini — and for any human joining mid-semester. `AGENTS.md` is the filename
several of those tools look for automatically; if yours does not, paste this
whole file into the conversation before asking it anything about the project.

**What this file is not.** Setup instructions. Those are in `README.md` and are
good — how to install, run the frontend and backend, configure `.env`, and use
the migration workflow. This file covers what the README does not: what the
product actually is, which rules are settled, and which mistakes an assistant
reliably makes when it guesses.

**Keep it current.** If you change a product rule, a decision, or the data model,
change it here in the same commit. A stale context file is worse than none,
because it is believed.

---

## 1. What we are building

TXST Lynx is a social platform for Texas State University students, for a
semester-long software engineering course (CS 4398, September–December 2026).
Sign-up is restricted to `txstate.edu` addresses.

It is forum-shaped rather than timeline-shaped. Content lives in **spaces**, and
there are three kinds:

- **General** — one campus-wide space for anything that belongs to the whole
  university.
- **Colleges** — a fixed, seeded set. Students do not create these. A student
  declares one home college.
- **Communities** — created and run by students, for a club, a course, a dorm,
  an interest. Ten built-in starter communities are marked `is_seeded`; those
  do not require a student creator or a fabricated Auth account.

A student posts into exactly one space. Others like it and reply in threaded
comments. Likes plus age produce a ranking, and each space has Hot, New and Top
orderings. A student follows spaces to assemble a personal feed.

Every post is screened by a machine-learning classifier **before** anyone but
its author can see it. Comments are not screened and publish immediately.
Students can report content and accounts that the classifier missed.

---

## 2. Rules that are already settled

These are decided. Do not propose alternatives unless explicitly asked to
revisit one — several were argued through and closed deliberately.

| Rule | Detail |
|---|---|
| **Upvotes only** | There is no downvote anywhere in this product. A like is the existence of a row. There is no `value` column holding `+1/-1`, and no score arithmetic. |
| **General is a place** | It is a destination you post *to*. Each post belongs to exactly one space. University initially shows General; its customized view combines selected destinations without changing where posts are stored. |
| **People and spaces can be followed** | A student can follow spaces and other active students. Student follows are one-way, with no friend requests. Migration `20261026000000_user_follows.sql` supersedes the original space-only FR-70 statement in the core migration. |
| **One `spaces` table** | Campus, colleges and communities are one table with a `kind` enum, not three parallel tables. This is decision `[D-2]` and reversing it costs six tables and every feed query. |
| **Supabase Auth owns identity** | We store no passwords. `public.profiles.id` **is** `auth.users.id`. |
| **`txstate.edu` only** | Enforced in the database by a trigger on `auth.users`, not only in application code. |
| **Private NetIDs** | New accounts receive a random provisional handle unrelated to the university email prefix. After verification, students choose their public username once on a dedicated page; the application does not permit later changes (FR-06). |
| **Screening precedes publication** | A post exists as `pending` and is invisible to everyone but its author until the classifier approves it. Comments are not screened; they are created `approved`. |
| **University moderation is automatic** | By default, any overall/category flag blocks publication. An experimental backend-only local opt-in can recheck lower-score text `violence`, alone or paired with `harassment`, for a confirmed past-incident or ordinary animal context; it is off by default. Screening failures stay pending with bounded retries; no human-review dependency at this feed level (FR-90–92). |
| **Colleges are seeded** | Ten of them, inserted by migration. Users cannot create a college. |

---

## 3. Stack and layout

Three programs that only talk over the network:

```text
Next.js (frontend/)  ──HTTP+JSON──►  FastAPI (backend/)  ──SQL──►  PostgreSQL (Supabase)
   what people see                      the rules                     the facts
```

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4 |
| Backend | Python 3.12+, FastAPI, SQLAlchemy 2.0, psycopg 3, `uv` |
| Database | PostgreSQL 16 hosted by Supabase, plus Supabase Auth |
| Planned | GSAP, three.js / React Three Fiber for a 3D college explorer |

```text
txst-social/
├── AGENTS.md                  # this file
├── README.md                  # setup, commands, endpoints, git workflow
├── frontend/                  # Next.js app; frontend/AGENTS.md is auto-generated by Next, ignore it
│   └── src/app/
├── backend/
│   ├── main.py                # FastAPI assembly, middleware, health endpoints
│   ├── database.py            # engine, sessions, get_db()
│   ├── models.py              # SQLAlchemy models — mirrors the migrations BY HAND
│   ├── auth.py                # shared authentication dependencies
│   ├── health_schemas.py      # small application/health response contracts
│   ├── profiles/              # routes.py and schemas.py
│   ├── posts/                 # routes.py and schemas.py
│   ├── comments/              # routes.py and schemas.py
│   ├── notifications/         # private inbox and read state
│   ├── images/                # routes, schemas, processing, worker,
│   │                          # caller Storage signing and worker byte transfers
│   ├── search.py              # GET /search/posts — title search (FR-80)
│   ├── moderation/            # client, context, worker and offline evaluation
│   └── user_social.py         # student search, public profiles and follows
├── supabase/migrations/
│   ├── 20260901212005_initial_schema.sql   # profiles, RLS enabled
│   └── 20260910200000_lynx_core.sql        # everything else — READ THIS ONE
└── docs/
    ├── documentation.md       # documentation standard the team agreed
    ├── learning.md            # learning resources, by topic
    ├── Two_Week_Sprint_Timeline.md
    └── txst-lynx-proposal.html
```

Feature folders own their routes and schemas; shared auth, database setup and
SQLAlchemy models stay at the backend root. Frontend components are grouped under
`src/components/{auth,comments,communities,images,layout,posts,profiles,ui}`.
`frontend/src/lib/api.ts` owns the shared HTTP/session helper; profile contracts
and API calls live in `frontend/src/lib/profiles.ts`. Image API helpers remain
in `frontend/src/lib/images/`. Run moderation CLIs from `backend/` with
`uv run python -m moderation.client` or `uv run python -m moderation.evaluate`.
Own and public profile routes both render `components/profiles/ProfileContainer.tsx`.
It owns loading, Auth refresh, cancellation, editing/sign-out and user follows;
`ProfileView.tsx` owns the shared banner/avatar, gold accents, metadata, sorted
posts and joined-space layout. Shared display fields are `ProfileDetails`;
private/pending-image fields stay on `CurrentProfile`. Public profile responses
include the same college and joined-space counts but no private processing state.
Public images use `/images/{id}/published-preview`; own images use owner-only
`/preview`. Profile links/search retain `/profile/{id}`, with own IDs redirecting
to `/profile`. Empty-state copy uses you/your for owners and they/their for others.

**`supabase/migrations/20260910200000_lynx_core.sql` and subsequent migrations
are the source of truth for the data model.** Read the core migration first;
`20260924191615_image_upload_pipeline.sql` adds private image uploads, and
`20260924205639_persistent_posts_and_likes.sql` adds ordered attachments and
replaces the old post content constraint. `20261026000000_user_follows.sql`
adds one-way student follows, superseding the original space-only FR-70 rule.
`20260926000000_automatic_post_moderation.sql` adds durable screening state and
full provider audits; it has not been applied to the shared database.

---

## 4. The data model

Twenty tables of ours, plus Supabase's `auth.users` which we do not own.

**Identity**
- `profiles` — a student. `id` is `auth.users.id`. Holds username, the timestamp
  of its one-time choice, an academic-setup completion timestamp, bio, a normalized major selection,
  optional academic level, home college, avatar and
  banner upload references, karma totals, admin flag, and suspension. `email` and
  `email_verified_at` are **mirrored from `auth.users` by trigger** — never
  write them from application code.
- `majors` — active TXST undergraduate catalog choices, including degree
  variants. Each belongs to one college so profile forms can filter and validate
  choices. They are profile metadata, not spaces, and do not resolve `[D-5]`.
- `colleges` — one row per college space: crest, accent colour, sort order.

**Places**
- `spaces` — General, colleges and communities, discriminated by `kind`.
  `is_seeded` explicitly permits built-in communities without `created_by`;
  other communities still require a creator.
- `follows` — `(user_id, space_id)` plus `muted`. Composite PK, so following
  twice is impossible rather than merely handled.
- `user_follows` — `(follower_id, followed_id)` plus `followed_at`. A separate
  composite-key table for one-way student follows; self-follows are forbidden.
- `moderators` — `(space_id, user_id)`. Deliberately separate from `follows`;
  moderating is not a stronger kind of following.
- `bans` — `(space_id, user_id)` with an optional expiry.

**Content**
- `posts` — one `space_id`, required title, and one `type` (`text` / `link` /
  `image`). Text requires a body; images may also have text; legacy links use
  `url`. `submission_id` makes post-create retries idempotent per author.
  Moderation attempt counts, retry time, claim/lease and exhaustion fields make
  committed pending rows a durable queue for the University worker.
- `post_media` — ordered `(post_id, position)` attachments referencing completed
  `image_uploads`, with object key and dimensions. A deferred database constraint
  requires media for image posts and forbids it for text/link posts. Nullable
  upload references/dimensions preserve legacy image keys.
- `comments` — threaded. `path` is an `ltree` holding the ancestry, so a whole
  thread loads in one indexed query with no recursion. `parent_id` is kept
  alongside it on purpose and the two must be written in the same statement.
- `image_uploads` — an owner, private Storage object key, file name, MIME type,
  byte size, browser-measured width/height, and upload timestamps. Independent
  of posts so the upload pipeline can be tested and reused before post creation.
  `uploaded_at` means transfer confirmed, **not moderation approved**. Source
  dimensions are browser-reported. A trusted worker independently decodes still
  images and generates purpose-specific WebP versions; see `docs/image-processing.md`.
- `image_variants` — immutable optimized versions per upload: post preview/expanded,
  avatar small/large, or one banner; measured size and dimensions, private object keys.
- `image_processing_checks` — asset-level screening audit, separate from post audits.
  Uploads carry durable processing claims, retries, original cleanup state and
  reference-aware asset retirement/deletion state.
- `image_storage_objects` — owner-scoped file/capacity ledger. Object rows retain
  confirmed deletion timestamps and orphan retry state; historical metadata costs
  no image storage.

**Engagement**
- `post_likes`, `comment_likes` — composite PK `(user_id, target_id)`. Unliking
  is a `DELETE`.
- `notifications` — recipient-scoped follow, post like and post comment events
  recorded transactionally by triggers. A group ID connects bundled events.
  Read timestamps are persisted per event and FastAPI owns inbox access.

**Safety**
- `moderation_checks` — label, score, decision, model, latency, full category
  results, policy version, content hash and attempt number. Written atomically
  with the publication decision; contains no signed image URLs or credentials.
- `reports` — what a person said. Targets exactly one of a post, a comment, or
  an account. Content reports go to that space's moderators; account reports go
  to site administrators, enforced by a CHECK constraint. `resolution_note`
  explains the outcome to the reporter.
- `post_report_checks` — one queued automated re-screen per reported post
  (claim/lease/attempts like new-post screening).
- `report_appeals` — one appeal per person, post and kind (`removal` by the
  author, `dismissal` by a reporter), decided by a site admin.

**Conventions throughout:** UUID primary keys; `timestamptz` everywhere, never
`timestamp`; soft delete via `deleted_at` with partial indexes that exclude
tombstones; counter columns (`like_count`, `follower_count`, karma) are caches
that must be written in the same transaction as the row they summarise.

---

## 5. Architectural rules

1. **The frontend never queries the database for application data.** It calls
   FastAPI, which answers in JSON. (One caveat — see §8.)
2. **Schema changes are migrations, committed to git.** Never change the shared
   database by clicking in the Supabase dashboard. `supabase migration new`,
   then `supabase db push`.
3. **`backend/models.py` mirrors the migrations by hand.** There is no
   autogeneration. Change one, change the other in the same commit.
4. **Requirements are numbered `FR-01` … `FR-99`** and the list lives at the top
   of `20260910200000_lynx_core.sql`. Cite them in commits, tests and status
   updates. The numbers are stable — never renumber, never reuse a retired one.
5. **Rules live in the database where they can.** `txstate.edu`, one-like-per-
   person, one-body-type-per-post, one-campus-space, report routing: all
   constraints, so violating them is impossible rather than discouraged.
6. **Row Level Security is on for every table.** A Supabase table with RLS on and
   no policy returns zero rows to the API — which looks exactly like a broken
   query. If a query mysteriously returns nothing, suspect RLS first.
7. **Rankings are computed on write, never on read.** `hot_rank` is a stored
   column: `log(greatest(like_count,1)) + extract(epoch from created_at)/45000`.
8. **Images never enter the database.** Store object keys; upload directly
   from browser to Storage using the student’s Auth session and an open reservation. Trusted background workers may
   read image bytes for validation, optimization and screening; API requests
   continue to carry metadata.

---

## 6. Open decisions

Marked `[D-n]` in the migration at the exact place they bite. **Do not silently
pick one** — if a question depends on an open decision, say so.

| ID | Question | Status |
|---|---|---|
| `[D-1]` | Who owns authentication? | **Closed** — Supabase Auth. |
| `[D-2]` | One `spaces` table or three? | **Closed** — one, with a `kind`. |
| `[D-3]` | Comment tree as a materialised `ltree` path | Implemented, not yet reviewed by the team. |
| `[D-4]` | What happens when the classifier does not answer? | **Resolved for new University posts:** remain pending; default 3 total background attempts, with 30s/120s retry delays. Exhausted posts remain private and show a failure notice. Settings are configurable; editing remains future work; owner-requested screening retries are implemented below. See `docs/moderation.md`. |
| `[D-5]` | Colleges or departments? | **Open.** The seed holds the ten real colleges, so computer science shares a bucket with biology and maths. Per-department would be ~40–50 spaces. One `INSERT` to change; large effect on how the product feels. |

---

## 7. Where the project is

Sprint 1 (Sept 1–13) — foundation — is essentially complete: both apps run,
they talk to each other, Postgres is connected through SQLAlchemy, migrations
are version-controlled, and the full schema is merged into `dev`.

Working endpoints today are `GET /health`, `GET /db-health`, `GET /profiles`,
`GET /auth/me`, `PATCH /auth/me`, and `GET /profile/options`. `/login` signs
existing users in through Supabase Auth and sends authenticated students to
the University feed at `/` after sign-in or email-code confirmation (FR-01/02).
New accounts instead open `/choose-username` after email confirmation. They must
choose a unique public username, then select college, major and student level on `/choose-college`
before continuing to `/profile`. The two components share `AccountSetupCard` for
the same background. `POST /auth/me/academics` validates both catalog choices and the student level,
atomically saves them, marks `academic_setup_completed_at`, and inserts the college
follow (FR-11/70). Retries cannot duplicate membership or rejoin after an unfollow.
College, major and student level remain editable through the existing profile editor, independently
of follows; usernames cannot change later (FR-06). Sign-in and the own-profile page
resume the first unfinished step. Signup lists only colleges with active catalog
majors; the existing undergraduate catalog does not cover all ten college spaces.
The signup trigger assigns an unrelated random provisional handle before this
choice. Apply `20261103000000_private_signup_usernames.sql`, the starter-spaces
migration and `20261105010000_academic_onboarding.sql` locally before running this
flow. The academic migration backfills already-chosen usernames as complete to
preserve existing accounts; new/provisional accounts must complete the new step.
Shared deployment remains subject to review.
FastAPI validates bearer tokens with the project's Auth server, then loads the
matching profile. Inactive accounts are rejected (FR-96); a reusable write
dependency requires verified email (FR-02). Post routes derive `author_id` from
that profile and check bans for the target space (FR-95).
Application queries still use the server's SQLAlchemy connection, not the
browser's Supabase client. Auth does not automatically apply viewer RLS to SQL.
General posts, ordered images, chronological feed reads and post likes now work
through `/posts`. Threaded comments and comment likes work through
`/posts/{id}/comments` and publish unscreened. The notification bell sits
immediately left of the account button (FR-40/41/50/51/70). A private inbox
shows new followers and other students' likes and comments on a post. The first
three of each post action show individually, and later activity bundles by post,
action and UTC hour. Links open the relevant post or profile. Apply
`20261203000000_notifications.sql` locally to enable event recording. Its unique
version resolves the collision with the post reports migration.
`GET /search/posts` searches
post titles with the feed's visibility rule and cursor (FR-80, FR-66); the
box above the University feed opens `/search/posts?q=…`. Post search still covers
titles only; bodies and comments are not searched. `/search` is discovery search:
typing searches students, colleges and community spaces, with an All/Students/
Colleges/Spaces dropdown to narrow the query. Student results retain profile links;
space results retain college/community URLs. Requests are debounced and canceled
on query/category changes; category failures preserve other successful results.
`GET /spaces?q=&kind=college|community` searches active space names and slugs
with a 25-result cap; descriptions are excluded and unfiltered directory reads are unchanged.
Search terms are capped at 50 characters and LIKE wildcards are matched literally.
No additional search migration is required.
Post reports work on `feature/report` (FR-97). Each report queues one grouped,
cooldown-limited automated re-screen. A flag removes the post, and a clean
result dismisses the reports. Authors can appeal removals and reporters can
appeal dismissals. Site admins (`profiles.is_admin`) decide on `/admin/appeals`.
Comment and account reports remain schema only. See `docs/moderation.md`.
`GET /posts?space=<slug>` reads any space's feed (default `general`). `/colleges`
shows an animated 2D college carousel linking to `/colleges/[slug]` feeds (FR-13).
College feed names and slugs remain in `frontend/src/lib/colleges.ts`; presentation copy, themes,
tags, PNG paths and per-character transforms live in `frontend/src/lib/college-carousel.ts`.
Artwork is served from `frontend/public/colleges/`. Browsing does not change the
student’s home college; the confirmation action opens the selected feed.
The application and Colleges explorer use Arial with Helvetica and generic
sans-serif fallbacks for body text and headings, with no external font downloads. The global GUI uses a dark-to-light gray page background behind cream, maroon and gold surfaces,
with rounded cards, stronger shadows and visible navigation/focus states; carousel
layout and animation styles remain scoped to this page.
It supports keyboard navigation, reduced motion and an explicit feed action. `POST /posts` takes an optional
`space` slug (default `general`); a college page's Create post button opens
`/submit?space=<slug>`. Post responses include `space_name`. The moderation worker
screens General, college and community posts with the same publication rules.
University and college pages share `frontend/src/components/posts/SpaceFeed.tsx`.
Pass a space slug to reuse its loading, cursor pagination, error
retries, Auth refresh and post-card actions (FR-13/60/66). Pages own headings,
banners and Create post links; changing spaces resets the feed and cancels stale
requests. This frontend refactor does not change stored post destinations.
University now offers a visible Newest first/Hot/Top dropdown (FR-61–63). FastAPI
sorts by creation time, stored `hot_rank`, or likes, with descending ID ties and
a cursor for that ordering (FR-66). `FeedCustomizer.tsx` replaces the banner
tagline with a checkbox dropdown: General first under Spaces, followed communities,
then Colleges, including the profile's main college and other followed colleges.
General and the active main college are always selectable without follow rows;
only General is checked by default; the main college is optional. Customization never inserts follows.
Checking boxes edits a draft; Apply combines the selected feeds, and Reset to
General restores General alone. Selections are page-local; refresh restores
General alone. Account changes reset selections and sorting; token refreshes preserve
them. Unfollowed spaces are removed, falling back to General if none remain.
`GET /posts?spaces=general&spaces=gaming&sort=hot` accepts repeated
space slugs; selections other than General and the main college must be active
followed colleges/communities of the authenticated caller. Omitting `spaces` keeps the existing single `space`
filter and General default. Sorting and visibility checks apply before pagination;
changes cancel old requests and reset the cursor. No new membership table or
schema migration is introduced. Customization does not change post destinations,
follow membership or the scope of post-title search (FR-60/64/66/70).
`/spaces` shows General spaces ordered by follower count (highest first, name breaks ties)
in two horizontally scrolling rows of compact cards, with icons, names,
descriptions and the shared follow controls. Left/right arrows scroll both rows,
disable at either end, and respect reduced-motion preferences. Native touch and
keyboard scrolling remain available. Colleges keep their own directory.
General spaces contains seeded communities; User Spaces below it contains
non-seeded communities and shows an empty table state until data exists.
Both groups use `components/spaces/SpaceSection.tsx` for independent scrolling,
follower sorting, headings and empty states. Space API responses expose the
existing `is_seeded` flag. Create Space opens `/spaces/create`; verified accounts
submit name, unique 3–21-character lowercase URL handle, description, optional
rules and an optional approved icon through `POST /spaces` (FR-20/21/24).
The server sets community kind, creator and `is_seeded=false`, then atomically
inserts the space, creator moderator and creator follow. Exact retries return
the existing space; handles used by other content return 409. `create` is reserved.
The shared provider reloads and opens `/spaces/[slug]`; search, posts, sidebar
and profile membership reuse existing endpoints. Creation forms clear on account
changes. No owner management/moderator controls are added in this slice.
`/spaces/[slug]`
renders community feeds; existing college URLs remain `/colleges/[slug]`.
`AppShell.tsx` replaces the narrow root wrapper on University and post-search results with a left
`SpacesSidebar`, sticky on wide screens and collapsible above the feed below
1200px on University and 1280px on post-search. Boko appears near the bottom of
University's wide left sidebar below its panels. Equal outer grid columns keep the 48rem feed wrapper centered
in the viewport independently of the left sidebar.
The desktop sidebar is anchored to the left page padding with a 224px maximum
width and compact spacing; it does not move the centered feed.
University and post-search also have a right `CollegesSidebar`, using the same white
card/gold top. The profile's home college has a large shared icon and serif name;
other followed colleges appear in a smaller independently scrolling list.
Community-only Your Spaces on the left shows five rows before scrolling; college
follows live on the right. Both sidebars collapse above the feed on smaller screens.
All ten colleges have distinct shared SVG icons, also shown on `/colleges` and
college follow rows. College pages expose the shared follow control; editing a
profile reloads sidebar data so a changed home college appears immediately.
University, post-search, college and individual community feeds share the wider
48rem maximum width; college pages do not add a second padded width wrapper.
Individual college and space pages keep the centered wrapper without this sidebar.
Sidebar lists use `SpaceList`'s compact variant: linked icon and name only,
without follower counts or follow/unfollow controls.
`SpacesProvider` shares viewer-specific follow state across navigation, moves
followed spaces above suggestions, and clears pending reads/writes on account
changes. Own and public profile pages show persisted joined spaces.
`GET /spaces`, `GET /spaces/{slug}` and `GET /profiles/{id}/spaces` provide the
metadata; `PUT`/`DELETE /spaces/{slug}/follow` use the authenticated profile ID.
Follow requires verified email; unfollow requires an active account. General is
not followable. Existing `follows` rows are the source of membership; no profile
array or second membership table is added (FR-24/70–73).
Apply `20261105000000_starter_spaces.sql` locally before running this checkout.
It seeds Study Groups, Campus Events, Gaming, Art, San Marcos Life, Technology,
Cooking and Sports, removes direct browser follow writes, and maintains follower
counts transactionally with a database trigger, including cascade deletes.
`20261105020000_music_space.sql` adds Music as the ninth starter community,
including its own music-note icon through the shared `SpaceIcon` component.
`20261105030000_pets_space.sql` adds Pets as the tenth starter community,
using the shared paw icon.
`20261105040000_user_space_icons.sql` adds `spaces.icon_image_upload_id` and
reference guards/cleanup tracking. Icons reuse avatar compression, quotas and
moderation; only the creator's ready avatar-purpose upload can be attached.
The form waits for screening; rejected/failed photos must be removed, replaced
or retried using the existing image controls. Public preview/Storage policies
permit approved icons on undeleted spaces; originals remain private. Cleanup
protects live space references and queues detached/deleted-space icons.
`SpaceAvatar` displays approved photos across cards, feeds, search and profile lists,
falling back to built-in symbols. This slice adds no uploaded space banners.
When explicitly enabled, the FastAPI lifespan starts a University moderation worker
(FR-90–92), selecting
eligible pending posts oldest first, including the backlog. OpenAI screens
title/body plus attached images; by default any flag blocks, otherwise the post
is approved. Each image uses a separate request with the title/body. All images
must pass for approval; the first flag blocks the whole post, while a request
failure before a blocking verdict leaves it pending for retry. The JSON audit
retains each checked image's position and result without signed URLs (FR-90–92).
The local, disabled-by-default `MODERATION_CONTEXT_RECHECK_ENABLED`
option can let a second model clear a lone lower-score text `violence` flag, or
the combination of `violence` and `harassment` when it identifies a past
incident or ordinary animal context and both scores are below the experimental
ceilings.
Claims and retry counts persist across restarts; stale results cannot publish.
Audits and verdicts commit together. Pending cards refresh via `GET /posts/{id}`
and show exhausted failures. There is no human review or account suspension in
this slice. Report-handling rules are saved for later work (FR-97–99).
An offline contextual evaluation compares the default any-flag rule with this
candidate on synthetic text cases; the optional worker path is for local tests
only pending representative, independently labeled evaluation.
Results and limitations are in `docs/moderation.md`.

Apply the moderation and `20261022072231_image_variants.sql` migrations before
running this checkout. The latter is not deployed to the shared database.
Enable `IMAGE_PROCESSING_ENABLED` separately from `MODERATION_ENABLED`. The image
worker decodes still images (25 million pixel cap), strips metadata, generates
WebP versions and screens the largest version before marking an asset ready.
Post assets produce preview + expanded versions; avatars produce small + large;
banners produce one. Presets/quality live in `backend/images/processing.py`.
Shared image state and retry eligibility live in `backend/images/lifecycle.py`.
Posts wait for image processing without consuming post-screening attempts, then
retain title/body-plus-image screening. Any rejected attachment blocks its pending
post even if another attachment is still processing or has failed. Both workers
send bounded inline image
bytes, so local loopback Storage no longer needs to be fetchable by OpenAI.
Normal upload/preview routes still use caller JWTs; worker transfers require the
backend-only Storage secret. Lifecycle/RLS tests use a disposable local database
and mock provider/Storage HTTP. The separate opt-in
`backend/tests/test_image_storage_integration.py` exercises real local Auth/Storage,
with temporary accounts/files and no OpenAI calls. It reads local CLI configuration,
rejects remote destinations and requires local workers to be stopped; see
`docs/image-processing.md`. Shared deployment remains pending.

Avatars and banners now require asset-level screening. Pending profile selections
are separate from active references: old approved assets stay visible until a
replacement passes; rejection/failure preserves them. Active approved profile
assets support signed public previews, including small avatars beside posts.
The pending-image notice owns polling and refreshes the profile after processing,
including successful owner retries. Feed serialization batches pending-image
states; moderation fields load with each post, without schema probes or deferred
reads.
Original input files are deleted through Storage after terminal processing and
safe reservation closure. Legacy signed inputs retain at least 7,500 seconds after token issuance. Expired abandoned
transfers and invalid images receive safe cleanup; infrastructure failures retain
their completed inputs for recovery. Account rates, storage
budgets and reference-aware hard deletion are implemented below. Changing presets
affects future processing; ready assets are not regenerated. Existing uploads queue for processing; old profile assets are hidden
until approved. Previously approved image posts return to pending for processing
and screening. Legacy sources shared across purposes may require re-upload.


`/upload-test` is a Next.js page for the reusable image upload pipeline (FR-32).
Drag/drop or browse one JPEG, PNG, or WebP up to **10,000,000 bytes (10 MB)**;
display byte size, dimensions and aspect ratio. An optional browser editor offers
drag cropping, ratio presets, pixel controls and proportional downscaling (maximum
export edge 4096 px). Save replaces the local selection after revalidation;
Discard preserves it. Every selection is automatically resized/re-encoded before
transfer to at most 2 MB (WebP, with JPEG fallback). The untouched source stays local. Editing an uploaded selection creates a new asset on
the next submission, never overwrites the old object. FastAPI `/images` reserves an owner-scoped
object key with a 15-minute authenticated reservation; the browser transfers bytes directly
to the private `post-images` bucket. Completion checks Storage size/MIME metadata.
Only the owner can list uploads or get an upload preview; post image previews
also permit readers of approved posts. Verified, active
accounts are required for writes (FR-02/FR-96). Apply the image-upload migration
before testing persistence. Upload routes need no service-role key; the separate
moderation worker needs backend-only elevated Storage access. See
`docs/image-uploads.md` for setup, limitations and the post integration seam.

Implemented slice: persistent General posts with required titles,
text only, images only, or text plus up to four ordered images. `post_media`
replaces `posts.image_key`. Existing links remain readable. The main feed has
no mock posts and uses cursor pagination, most recent first. Verified signed-in
students can like/unlike through FastAPI; counters, karma and hot rank change
atomically, and direct browser writes to `post_likes` are denied by RLS.
New posts begin author-visible `pending`; the worker publishes only after a
complete unflagged screening result. Failed screening never approves a post.

Verified authors can soft-delete their own posts from the feed (FR-34), with
confirmation, through `DELETE /posts/{id}`. The API returns viewer-specific
`can_delete`; deletion decrements the space count in the same transaction.
Media/audit metadata is retained; unused image bytes are queued for reference-aware
hard deletion through the Storage API (FR-32/34).

Image reservations share a per-account rolling limit of **10 per minute and 40
per hour** across posts, avatars and banners (FR-32). A reservation counts even
if signing, transfer or moderation fails, or it is soft-deleted. Generated
variants and repeated completion calls do not count again. The API locks the
account's profile row until the reservation commits, so requests across API
processes cannot spend the same final slot. HTTP 429 includes `Retry-After` and
a wait message. `GET /images/policy` exposes these limits and the four-image post
cap; backend constants live in `images/schemas.py`. New attachments are also
bounded by a database trigger; existing posts with more images remain intact.
Apply `20261022094443_image_upload_limits.sql` before running this checkout.
Account image storage is capped at **50,000,000 bytes**, shared across all image
purposes, with at most **10 unfinished uploads/jobs**. `image_storage_objects`
tracks physical object keys, confirmed sizes, pending writes and confirmed deletion;
`image_uploads.processing_reserved_bytes` holds processing headroom. Assets count
once regardless of post references, and source-size metadata after confirmed
removal costs nothing. Unknown source transfers reserve the full bucket limit
(2 MB for new authenticated uploads), then reconcile to confirmed size; processing reserves 2 MB for posts,
250 KB for avatars and 1 MB for banners. The encoder enforces per-variant byte caps.
The composer uses atomic `POST /images/batch` before transferring a multi-image
selection. `GET /images/budget` returns stored/reserved/available bytes and slots.
Terminal jobs release their unfinished slot and reconcile headroom to retained
files; failed/uncertain writes remain charged until deletion is confirmed. Source
cleanup also handles expired abandoned uploads and terminal failures after the
reservation deadline (15 minutes) or terminal processing. Existing signed uploads
keep their original 7,500-second token horizon and 10 MB source reservation. New
Storage INSERTs require the exact open owner reservation; overwrites are denied.
A Storage metadata-write trigger locks the reservation and rejects late writes
even from internal Storage roles after completion/expiry/deletion. Apply
`20261022120000_authenticated_image_uploads.sql` before starting this checkout;
stop old API/workers first and restart the frontend too. Backend decoders retain
the legacy 10 MB input limit for already stored originals. Four new post images
reserve 16 MB. Browser preparation settings live in `image-prepare.ts`; final
variant presets remain in `backend/images/processing.py`.
Staged-write cleanup handles interrupted worker files.
Apply `20261022095634_image_storage_budget.sql`; its backfill uses Storage inventory
for historical files. Accounts already over budget are blocked from new uploads;
existing published content is preserved. Stop image workers during deployment
and restart them after all migrations; older worker code does not maintain the ledger.
Reference-aware hard deletion runs in the image worker (`images/cleanup.py`).
Unattached uploads get 24 hours; deleting a post, detaching/replacing a profile
asset, or an invalid/rejected asset queues cleanup after five minutes.
Recoverable service failures are protected from automatic retirement. Every
undeleted post (including blocked/private/exhausted posts), current profile asset,
and valid pending selection protects its files. Failed pending selections may be
cleared while the old approved image is preserved. Suspended profiles retain
images; soft-deleted profiles do not protect them. Shared assets are retired only
after their final live reference disappears. Database reference guards and a
consistent account-before-upload lock order prevent reattachment/deletion races.
Retirement sets an upload tombstone and fences workers; unused variants are
removed through Storage; authenticated inputs need only safe reservation closure,
while legacy signed inputs still wait for token expiry. Confirmed
file deletion releases quota; failures persist error codes and retry with capped
backoff. `files_deleted_at` records completion. Uploads, media/variant metadata,
moderation audits and ledger tombstones remain, preserving rate history. This is
hard deletion of image bytes, not wholesale removal of content/audit rows.
Unlinked inventory orphans also get reference checks and delayed cleanup. Apply
`20261022102230_image_asset_cleanup.sql` before starting this checkout. All cleanup
requires the image worker and backend Storage credentials; no OpenAI request is
made by cleanup. No additional account/post hard-delete API is introduced.

Keep the upload/editor modules independent of posts. `ImageUploader` supports
selection-only mode for the composer and standalone transfer mode for the lab;
`PostComposer` owns ordered attachments and post submission. The profile editor
also uses standalone transfers for private avatar and banner assets, then submits
completed purpose-specific upload IDs as pending selections on `profiles`. Read
[posts and media](docs/posts-and-media.md) before extending these features.

Sprint 2 (Sept 14–27) is the first vertical slice: posts through every layer,
create and retrieve, browser to database and back.

**Branches:** `main` is stable, `dev` is where work integrates, feature branches
come off `dev` and go back via pull request. **Every merge requires two approvals.**
Test feature-branch migrations against local Supabase before review; coordinate
shared-database migration application after merge. See `docs/local-development.md`.
Do not work on `main`.

One-time deployment exception, authorized by the user on 2026-09-24:
`20260924191615_image_upload_pipeline.sql` was applied to the shared database
before merge because local Docker setup was blocked by disk space. Migration
history, table RLS, private bucket limits and ownership policies were verified.
A second explicit exception authorized this milestone's shared deployment:
`20260924204603_update_site_name.sql` and
`20260924205639_persistent_posts_and_likes.sql` are also applied. Migration history,
RLS and rollback-only integration checks passed. A third explicit exception was
authorized on 2026-09-29 so remote profile testing could proceed before merge:
`20260929052513_add_profile_student_level.sql`,
`20260929070000_profile_editing.sql`, and
`20260929080000_link_majors_to_colleges.sql` are applied, and migration history
was verified. The still-unmerged `20260926000000_automatic_post_moderation.sql`
has an earlier version number and must be included deliberately when it is later
deployed. These exceptions do not waive the two-approval merge rule or authorize
future shared migrations before review.
Keep all migration files when integrating branches; the shared database records
them as applied. Older code selecting `posts.image_key` must update with the
post-media migration.

---

## 8. Things assistants get wrong here

Ranked by how often a fresh model guesses wrong. Every item below has a specific
correct answer.

1. **The user table is `profiles`, not `users`.** `users` exists but it is
   `auth.users`, owned by Supabase, and we do not write to it. Code referring to
   a `users` table is wrong.
2. **There are no downvotes.** Suggesting a `value` column, a `votes` table, or
   score arithmetic contradicts a settled decision. A like is a row.
3. **General is a posting destination.** It is one row in `spaces` with
   `kind = 'campus'`. University initially shows General, with a customized
   view combining General and selected followed spaces/colleges.
4. **Colleges, communities and General are one table.** Do not propose a
   `communities` table; `[D-2]` closed this.
5. **Student follows and space follows are separate.** `follows` points at
   spaces; `user_follows` points from one profile to another.
6. **We store no passwords.** No `password_hash`, no bcrypt, no session table.
   Supabase Auth handles login, sessions and the verification email.
7. **`profiles.email` is trigger-maintained.** Application code writing it is a
   bug. Same for `email_verified_at`.
8. **A `pending` post is not a draft.** It is submitted and awaiting the
   classifier. Its author sees it; nobody else does.
9. **Do not suggest editing the database directly.** Every change is a migration
   file in `supabase/migrations/`.
10. **`comments.path` is not decoration.** It is how threads are read. Writing a
    comment without setting `path` and `parent_id` together breaks the tree.

---

## 9. Known inconsistencies

Real, unresolved, and worth knowing before you trust any single document.

**Naming is settled:** the official site name is **TXST Lynx**, used in UI,
metadata and documentation. The GitHub repository remains `txst-social`.
Migration `20260924204603_update_site_name.sql` updates the FR-01 error message
on existing databases; it was applied under the explicit exception above.

**Post likes and student follows write through the API.** The post-media migration removes the old
browser INSERT/DELETE policies on `post_likes`, ensuring counters cannot be
bypassed. The user-follow migration allows direct writes only for the caller's
own verified account, but the frontend uses FastAPI so account and target checks
stay consistent. Space follows now write through FastAPI; the starter-spaces
migration removes the old browser write policy and adds transactional counters.
Older direct-write policies for comment likes still exist; reconcile those when
extending that feature. Auth and signed
Storage transfers remain intentional browser integrations.

---

## 10. Answering questions about this project

- Read `supabase/migrations/20260910200000_lynx_core.sql` before answering
  anything about data. It explains its own reasoning at length.
- Cite `FR-` numbers when a requirement is relevant.
- If the answer depends on `[D-4]` or `[D-5]`, say so instead of assuming.
- Prefer the boring solution. This is a semester project run by five people who
  are learning most of this stack as they go, and the deadline is fixed.

## Image failure protection (FR-32/90–92)

Apply `20261023010000_preserve_recoverable_images.sql` locally before running this
checkout; shared deployment remains subject to review. Stop all old API/workers
before migration and restart afterward. Do not test destructive changes against
shared data before review without an explicit coordinated exception.

`image_uploads.recovery_required` protects completed inputs after infrastructure
failures, including retries exhausted or interrupted. They remain charged once
until confirmed deletion. They are excluded from automatic unused-asset retirement
and original cleanup; pending profile references remain available for recovery.
Storage has a BEFORE DELETE guard for originals, including service-role requests:
only complete confirmed variant sets, invalid/expired inputs, or explicitly
retired/abandoned assets may lose the source. Bounded retries remain; recovery
retention has no automatic expiry. Owners can deliberately discard unused assets
with `DELETE /images/{id}` after active references are removed.

A credential failure pauses BOTH workers in that backend process. It preserves
the current input and refunds its credential-failed attempt, then claims no more
jobs or cleanup. Fix configuration and restart to resume; other machines are not
controlled by this process. `GET /workers/status` requires sign-in and reports
that process's worker ID, enabled flags and pause reason. Use one designated
backend for shared testing. Logs contain worker/job IDs and safe error codes,
never image data, provider bodies or credentials.

Owners can use `POST /images/{id}/retry` and `POST /posts/{id}/retry-screening`
(or the profile/feed/upload-test controls). Retries reuse the same asset and input,
check source accounting, unfinished slots and available processing headroom under
the account lock, and cannot approve/retry rejected content. Concurrent retries
are idempotent; no new original reservation or upload-rate charge is created.
Preserved inputs and uncertain files continue to consume storage. A missing or
already-deleted source requires re-upload. There is no way to recover removed
Storage bytes merely by resetting database metadata.
