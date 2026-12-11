# PLAN.md

Working plan for the current sprint. **Not fixed** — we revise this as we go.
The full semester breakdown lives in `docs/Two_Week_Sprint_Timeline.md`.

Read `AGENTS.md` and `supabase/migrations/20260910200000_lynx_core.sql` before
starting. Cite `FR-` numbers (top of that migration) in commits and PRs.

---

## Post reports and appeals (`feature/report`, FR-93, FR-96, FR-97, FR-98)

Students report approved posts that automatic screening missed. Each report
queues an automated re-screening of the post. Either side can then appeal the
outcome, and a site admin (`profiles.is_admin`, one of the project creators)
makes the final call. This deliberately adds a staffed human step at the
appeal stage only; first-pass screening stays automatic.

### Steps

1. Migration `20261130000000_post_reports_and_appeals.sql`:
   - `post_report_checks` is one queued re-screen per post. Its primary key
     groups duplicate reports into one job.
   - `reports.resolution_note` holds the explanation shown to the reporter.
   - `report_appeals` holds one appeal per person, post and kind.
   - RLS is on, with no browser policies.
   - Mirror all of it in `models.py`.
2. `POST /posts/{id}/report` accepts a reason and optional detail. Only
   approved posts by someone else can be reported, once per person. The first
   report queues a re-screen. Later reports join the queued check, and a
   10-minute cooldown follows each completed check. Report counts never remove
   anything on their own.
3. Worker: after new-post screening, re-screen the oldest queued post with the
   same rules and audit table (`policy_version = report-recheck-v1`).
   - A flag changes the post to `removed` and resolves its open reports.
   - A clean result dismisses the open reports with an explanation.
   - Failures retry with the existing limits. Once retries run out, the
     reporter sees "Automated review could not be completed."
4. `POST /posts/{id}/appeal`:
   - The author can appeal a removal.
   - A reporter can appeal a dismissal or a check that could not finish.
   - `GET /reports/mine` lists the caller's reports, removed posts and appeal
     states.
5. Admin only:
   - `GET /admin/appeals` lists appeals with the post, its reports and the
     latest automated result.
   - `POST /admin/appeals/{id}/decision` upholds or overturns. Overturning
     restores or removes the post and closes that post's other open appeals
     of the same kind.
   - Admins cannot decide their own appeals.
6. Frontend:
   - A Report form on post cards.
   - A notice on removed posts.
   - A `/reports` page ("Reports & appeals").
   - An admin-only `/admin/appeals` review page, linked from `/reports` only
     when the admin queue loads (`/auth/me` deliberately omits `is_admin`).
7. Tests, `docs/moderation.md`, README endpoints, AGENTS.md/CLAUDE.md status.

**Constraints:** Approved posts stay visible until a re-screen or an admin
decides otherwise. Failed checks never count as violations. Granting
`is_admin` is a data change made by SQL on each database, not a UI action.

**Non-goals:** reporting comments or accounts (FR-99), space-moderator
queues (FR-98 per space), appeals of posts blocked before publication,
account suspension, and notifications.

---

## In-app notifications (FR-40, FR-41, FR-50, FR-51, FR-70)

Implemented. The migration and engagement paths pass in a disposable
PostgreSQL test database. The shared deployment is pending.

The migration version is `20261203000000_notifications.sql` to resolve the
duplicate `20261130000000` version introduced when the two feature branches
merged (FR-40/41/50/51/70). Update filename references and verify unique versions
and identical SQL contents before deployment.

1. Record new student follows, post likes, and post comments in the same
   database transaction as the action. Skip self-activity and prevent duplicate
   follow or like notifications. Mirror the migration in `backend/models.py`.
2. Keep the first three likes and first three comments on each post as individual
   entries. Bundle subsequent activity separately by post, action, and hour.
   Count distinct students in each bundle and retain read state across sessions.
3. Expose a private inbox through FastAPI. Exclude activity on deleted or hidden
   content and remove undone follows and likes from the visible inbox.
4. Add the notification bell immediately left of the account button, with an
   unread count, links to the relevant profiles and posts, and a mark-all action.
5. Exercise the three action paths, grouping, duplicate likes, read state, and
   account isolation in a disposable database. Run frontend checks.

**Constraints.** Keep the current Supabase Auth and FastAPI boundaries. Show the
30 most recent entries and refresh the badge while the tab is visible.

**Non-goals.** Historical backfill, email and push delivery, comment-like alerts,
and shared database deployment.

---

## One-time signup username (FR-01, FR-02, FR-06)

Implemented in the checkout, including the college/major step. Auth/profile tests,
frontend tests, lint, TypeScript and the production build pass. The academic
migration and atomic membership flow pass in a disposable local database.
`20261105010000_academic_onboarding.sql` is also applied to the local Supabase
app database at the user's request; remote deployment remains pending.

1. Keep the neutral random provisional username on new Auth accounts. Record
   whether a username was chosen; mark existing developer profiles as complete.
2. Add a verified-account endpoint that accepts one nonblank unique username,
   commits it atomically, and rejects a second choice. Remove username edits
   from the ordinary profile update API.
3. Send newly confirmed accounts to a dedicated `/choose-username` page with
   the signup background, the requested heading and permanent-choice reminder.
   After success, open `/choose-college`, a separate component sharing the same
   setup background. Save required college, major and student level choices and
   join its college in one transaction, then open `/profile`. All three fields remain editable.
   Incomplete sign-ins resume the appropriate step; completed sign-ins open University.
4. Hide the application header on the choice page, update feature documentation,
   and run focused backend/frontend checks.

**Constraints:** Supabase Auth owns identity, profile IDs remain stable, and
the existing database uniqueness/format rules remain authoritative. Browser
profile writes go through FastAPI. Keep existing developer usernames unchanged.
**Non-goals:** Profile editor redesign, existing-account migration, moderation,
posts, or shared database deployment.

---

## Basic post search (`feature/search`, FR-80)

Sprint 5 asks to "begin basic search". The core migration already maintains
`posts.search_vector` (a generated `tsvector` over the title) with a GIN index,
so this pass is an endpoint and a page — no schema change.

### Steps

1. **`backend/search.py`** — new router with `GET /search/posts?q=&cursor=&limit=`.
   Match partially: every typed word as a prefix (`to_tsquery('english',
   'calc:* & tut:*')`, existing index, letters/digits only so input can never
   be a syntax error) OR the whole text as an escaped `ILIKE` substring. Apply the same `visible_to()` rule as the feed (approved,
   or the caller's own pending post); exclude tombstoned posts and spaces.
   Search every space, not only General, so college posts appear once they exist.
2. Order newest first and reuse the feed's `(created_at, id)` cursor, so paging
   is stable (FR-66) and shares one tested implementation.
3. Return the existing `FeedResponse`, so results render with `PostCard`.
4. Wire `search_router` into `main.py`; add offline tests in
   `backend/tests/test_search.py` mirroring `test_posts.py`.
5. **Frontend:** `lib/search.ts`, a `/search/posts?q=` page (results + Load more; `/search` is student search),
   and a `PostSearch` box above the University feed and on the results page. The
   navbar is kept free for a future site-wide search.
6. An empty search submits and clears results (the box is not `required`).
7. Update README endpoints, AGENTS.md §7 and CLAUDE.md status.

**Constraints:** No migration. Same visibility rule as the feed — search must
never reveal a pending/blocked post to anyone but its author. Query length
capped at 100 characters.

**Non-goals (this pass):** Searching post bodies (needs a migration to widen
`search_vector`), space-name search (FR-80, wait for the colleges work),
comment search (FR-81), relevance ranking, typo tolerance and indexed
substring search (both need a `pg_trgm` migration), and search-as-you-type.

---

## Account page UI (FR-01, FR-02)

Implemented. Frontend lint, all 22 tests, and the production build passed.

1. Give `/login` a clear page heading and a compact TXST Lynx introduction within the existing site layout.
2. Restyle the shared auth form for sign-in, sign-up, confirmation, loading, feedback, and redirect states. Keep labels and keyboard focus visible on mobile and desktop.
3. Run the frontend lint and build checks; review the page without changing authentication calls.

**Constraints:** Keep Texas State email validation, confirmation-code verification, and existing Supabase Auth behavior. Scope the design to the account page.
**Non-goals:** Database, backend, navigation, password-reset, or other-page changes.

### Login completion and confirmation copy (FR-01, FR-02)

1. Redirect successful password sign-ins and email-code confirmations to the University feed at `/`.
2. Redirect authenticated visitors who open `/login`; show only a brief transition state while navigation completes.
3. Remove the duplicate confirmation notice and "One more step" while keeping the destination email, code field, and spam-folder guidance.
4. Update the auth-flow documentation and run frontend checks.

**Constraints:** Keep Texas State email validation, Supabase Auth calls, and confirmation-code verification.
**Non-goals:** Backend or database changes, password reset, and feed redesign.

---

## Moderation (FR-32, FR-60, FR-90–92)

### Multiple-image screening (FR-32, FR-90–92)

Implemented and verified offline: 70 backend tests passed; 13 database
integration tests skipped. Live Storage/provider validation remains outstanding.

1. Screen each ordered attachment in its own request with the post title/body;
   retain the single text request for posts without images.
2. Combine category flags with OR and scores with maximums. Approve only after
   every attachment passes; stop and block on a flagged attachment. A failed
   check before a blocking verdict leaves the entire post pending for retry.
3. Preserve each checked attachment's position, signals, model and latency in
   the existing JSON audit, without signed URLs. Keep atomic publication,
   content hashes, retry limits and expired-lease rejection.
4. Add offline provider/worker regression tests for 1–10 images, later-image
   flags and failures, invalid responses, and audit privacy; update feature docs.

**Constraints:** Sequential requests, no partial approval, and no automatic
retry of exhausted posts. The existing five-minute worker lease remains the
publication deadline; each provider request retains its ten-second network
timeout and no SDK retries.
**Non-goals:** Schema/configuration changes, live provider or shared database
operations, local loopback image handoff, frontend changes, and retry tooling.

### Remaining moderation work

General posts start private and pending. The opt-in worker screens them
and publishes only an approved result; failed screening retries with a limit.
A separate, disabled-by-default local text recheck is being evaluated for
contextual false positives. Comments and user reports are later work.

1. Evaluate the contextual rule on representative, independently labeled posts
   before considering it for a shared environment.
2. Resolve local image-screening handoff and verify the full post flow locally.
3. Coordinate the moderation migration with the team after review, before
   enabling the worker against the shared database.

**Constraints:** No shared database changes before review and coordination.
Unscreened posts stay private, and this feed has no human-review dependency.
The detailed workflow, local recheck plans, results, and limitations live in
[moderation.md](moderation.md).

---

## Registration (`Signup` branch)

Registration, posts (text/image), likes, and moderation (on a separate
unmerged branch) are done. Comments are the next big product gap: the
`comments`/`comment_likes` tables and `Comment`/`CommentLike` models already
exist (materialized `ltree` path, per `[D-3]`), but there is no router, no
endpoint, and no UI — `PostCard` shows a comment count with nothing behind it.

**Relevant FRs:** FR-02 (verified email gates commenting), FR-35 (one indexed
query reads a whole thread via `path`), FR-36 (`posts.comment_count` is a
denormalized cache, written in the same transaction), FR-41 (depth limit,
UI must support at least 8 levels), FR-43 (soft delete), FR-45/FR-50/FR-51
(comment likes — upvote only, same as posts), FR-90 (screening applies to posts only — see below).

**Moderation stance:** comments are **not screened**. They are created
`approved` and are visible to everyone immediately. The University worker screens
posts only (FR-90–92). Comments use the same read rule as `posts/routes.py`'s
`visible_to()` — `approved` or the caller's own — so a comment later set to
`blocked`/`removed` (FR-93) is hidden from others.

### Steps

1. **`backend/comments/schemas.py`** — `CommentCreate` (`body`, optional
   `parent_id`), `CommentResponse`, `CommentThreadResponse`. Mirror
   `posts/schemas.py`'s style (`ConfigDict(extra="forbid")`, etc.).
2. **`backend/comments/routes.py`** — new router:
   - `GET /posts/{post_id}/comments` — full thread, ordered by `path`
     (one query, no recursion, per `[D-3]`). Same `approved`-or-own
     read rule as posts; `deleted_at` tombstones excluded.
   - `POST /posts/{post_id}/comments` — `require_verified_profile`, ban
     check (reuse `check_ban` from `posts/routes.py`), compute the new row's
     `path`/`depth` from the parent (top-level if `parent_id` is `None`),
     enforce the depth constraint, bump `posts.comment_count` atomically in
     the same transaction.
   - `PUT`/`DELETE /posts/{post_id}/comments/{comment_id}/like` — mirrors
     `set_like` in `posts/routes.py`; updates `comment_karma`, not `post_karma`.
   - `DELETE /posts/{post_id}/comments/{comment_id}` — soft-delete own
     comment, mirroring `delete_own_post` (FR-43).
3. **`GET /posts/{post_id}`** — doesn't exist yet; needed for a post detail
   page. Reuse `load_visible_post` + `serialize_posts`.
4. Wire `comments_router` into `main.py`.
5. **Frontend:** `lib/comments.ts` (mirrors `lib/posts.ts`), a post detail
   page at `frontend/src/app/posts/[id]/page.tsx`, a `CommentThread`/
   `CommentItem` component (indent by `depth`, reply box per comment, a
   top-level composer). Link `PostCard`'s comment count to the detail page.
6. Manual verification: post a comment, reply to a reply (depth > 1, confirm
   ordering), like/unlike, delete own comment, confirm `comment_count` on
   the post stays correct throughout.

### Non-goals (this pass)

- No classifier screening for comments — see moderation stance above.
- No comment editing (`edited_at` exists in the schema; building the edit
  flow is separate work).
- No reports on comments (FR-97–99 — already deferred project-wide).
- No thread collapsing, lazy-loading, or virtualization for huge threads —
  render the full thread per load; fine at this project's scale.
- No changes to post likes/posts/routes.py beyond adding `GET /posts/{post_id}` and
  exporting `check_ban`/`load_visible_post` if needed for reuse.

---

## Earlier post milestone (historical plan)

This sequence records the earlier post slice; consult current feature docs for
implementation status.

1. General-only retrieval and authenticated text creation (FR-30, FR-60),
   including per-space bans (FR-95). Derive authors from the verified
   profile. New posts stay pending and are visible to their author (FR-90).
2. Add ordered `post_media`, migrate existing image keys, then private
   Storage uploads and an image-capable composer/card (FR-31, FR-32).
   Required titles remain; support text only, images only, and text plus
   images.
3. Verify persistence after refresh and pending-media isolation across
   accounts.

The earlier post plan predates automatic moderation; see [moderation.md](moderation.md)
for the current screening workflow.
Comments, persistent likes, advanced ranking, and gallery features are
outside this slice.

_Revise this file whenever the plan changes. Keep it short._
