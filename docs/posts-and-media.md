> Current image lifecycle: [optimized image assets](image-processing.md) covers
> trusted WebP processing, preview/expanded delivery, profile moderation and
> temporary-original cleanup and reference-aware hard deletion of unused file bytes.

# Persistent posts and reusable images

The University feed initially reads General posts alone, newest first, with Hot and Top
available from the sort dropdown. Customize your feed combines checkbox-selected
sources: General and followed communities under Spaces, then the main college and followed Colleges.
Only General is selected initially. The main college remains available as an unchecked option;
neither requires a follow row. Apply commits the
draft; Reset to General selects General alone. Empty drafts cannot be applied.
Selections last until refresh/navigation away and reset on account changes.
Unfollowed sources are removed; no remaining sources falls back to General.
Individual space pages still display their own destinations. `/submit` saves
a required title with text, images, or both (FR-30/31/32/60). New posts are
`pending` and visible only to their author (FR-90). The background moderation
worker screens General text and images, then approves or blocks; failures retry
with a finite limit under [D-4]. Saving/uploading alone never approves content.
Apply the automatic moderation migration and configure the worker as described
in [moderation](moderation.md).

## Module boundaries for contributors and agents

| Layer | Files | Contract |
|---|---|---|
| Image validation | `frontend/src/lib/images/image-policy.ts`, `image-file.ts` | Inspect a `File`; return `SelectedImage` with dimensions, errors and a local preview URL. Policy comes from FastAPI. |
| Browser editing | `image-edit.ts`, `components/images/ImageEditor.tsx` | Work on a local selection. Save exports and revalidates a new `File`; Discard preserves the selection. No network or post knowledge. |
| Selection UI | `components/images/ImageUploader.tsx` | Default mode transfers one image and calls `onUploaded(SavedImage)`. `selectOnly` mode calls `onSelected(SelectedImage \| null)` and leaves transfers to its caller. |
| Image transfer | `lib/images/image-api.ts` | `uploadImage` reserves metadata, transfers directly to private Storage, then confirms completion. Returns `SavedImage`; never creates a post. |
| Post orchestration | `components/posts/PostComposer.tsx`, `lib/posts.ts` | Own title, body, attachment order and submission retry ID. Upload selected files, then send completed image IDs to `/posts`. |
| Image API | `backend/images/routes.py`, `backend/images/storage.py`, `backend/images/schemas.py` | Own upload policy, authorization, reservations, completion and Storage signing. |
| Post API | `backend/posts/routes.py`, `backend/posts/schemas.py` | Validate content, derive author from Auth, check bans and attachment ownership/completion, save post and ordered references atomically. |
| Space feed | `components/posts/SpaceFeed.tsx` | Shared loading, empty/error states, reload, server sorting, cursor pagination and Auth refresh. Accepts a space slug, optional selected slugs, sort and empty message; pages own headings and navigation. Cancels stale requests when the space, selection, sort or viewer changes. |
| Post presentation | `components/posts/PostCard.tsx` | Authorized image previews, screening polling, persistent likes and deletion, with callbacks updating the shared feed. No mock post data. |

For another image use case (for example a community cover), reuse the selector,
editor and transfer functions. Add that feature's own association and permission
checks. Do not add post IDs or post creation calls to the image modules. These
modules accept images only; supporting other file types requires a separate
policy and validation path. The existing bucket name `post-images` is a storage
detail, not a post foreign key on an upload.

`ImageUploader` owns its preview URLs and revokes them on replacement/unmount.
Its parent must not revoke those URLs. `onSelected(null)` means validation or
editing is in progress, or the selection is invalid; disable submission until a
valid selection arrives. The component renders a `div`, so it can live inside
the composition form without nested HTML forms. `disabled` blocks selection
during submission. `/upload-test` continues exercising standalone upload mode.

## Data and API contracts

Migration `20260924205639_persistent_posts_and_likes.sql` replaces
`posts.image_key` with `post_media`. Its primary key is `(post_id, position)`;
each attachment stores an upload reference, object key and dimensions. New posts
reference owned, completed, nondeleted post-purpose `image_uploads`.
Processing/screening must finish before publication; feed URLs resolve `preview`,
and the expanded viewer requests `expanded` only on click. An upload can be reused
across posts, but cannot appear twice in one post. Legacy image keys are backfilled
with nullable upload references/dimensions instead of invented metadata.

Text posts require a body and no attachments. Image posts require attachments
and may also have a body. Existing link posts remain readable with their original
URL semantics. A deferred database constraint checks attachment/type consistency
at transaction commit. Images stay in Storage; only references and metadata enter
PostgreSQL. `backend/models.py` mirrors these migrations by hand.

| Endpoint | Behavior |
|---|---|
| `POST /posts` | Verified active account required. Accepts `submission_id`, `title`, optional `body`, ordered `image_ids`. Saves to General as pending. |
| `GET /posts?space=general&sort=new&limit=20&cursor=...` | Approved posts plus the signed-in author's own posts, excluding soft-deleted posts/spaces. Supports `new`, `hot`, `top`; returns `items` and `next_cursor`. |
| `GET /posts?spaces=general&spaces=gaming&sort=hot` | Combines selected slugs. General and the caller's main college need no follow; other selections must be active colleges/communities followed by the authenticated caller. `spaces` overrides the single `space` filter. |
| `GET /posts/{id}` | Same visibility rules; pending cards poll this to show screening results or exhaustion. |
| `DELETE /posts/{id}` | Verified active author only (FR-34). Soft-deletes the post and decrements the space count atomically. Returns 204; missing, other authors' and already-deleted posts return 404. |
| `GET /posts/{id}/media/{position}/preview` | Checks post visibility before returning an expiring Storage URL. |
| `PUT /posts/{id}/like` | Sets the authenticated verified student's like. Repeated requests do not add extra likes. |
| `DELETE /posts/{id}/like` | Removes that student's like; retries do not reduce the count again. |

Limits: title 1–300 characters, optional body up to 20,000 characters, up to 4
images. Blank text is treated as absent; at least text or one image is required.
Selections accept JPEG, PNG or WebP up to 10,000,000 bytes; browser preparation
produces an upload of at most 2,000,000 bytes before reserving space. Browser editing remains
optional; feed images use their natural ratio with `object-contain`. No permanent
crop is imposed by rendering. See [image details](image-uploads.md) for editing,
format and trusted-validation limitations.

Feed ordering is descending creation time (New), stored `hot_rank` (Hot), or
`like_count` (Top), with descending ID ties and an opaque cursor for that order
(FR-61–63/66). Filtering and ordering happen in SQL before pagination across all
selected sources. Hot reads use transaction-local full float output precision so
cursor boundaries preserve the exact stored rank even on connections that normally
round floats. Hot/Top ranks can change when likes change between requests;
the frontend deduplicates appended posts, but pagination is not a frozen snapshot.
Like rows, cached counts, author
karma and stored hot ranking change in one transaction under a post row lock
(FR-50/51/52/54). Browser INSERT/DELETE
policies on `post_likes` are removed: all post like writes must use FastAPI.

Likes and comments from other students on published posts also record private
notifications in the same transaction (FR-40/41/50/51). The inbox excludes
undone likes and hidden or deleted content. See the
[notification endpoints](../README.md#notifications-fr-40-fr-41-fr-50-fr-51-fr-70).

Private Storage retains owner access. A separate SELECT policy permits reading
ready variants attached to approved, nondeleted posts in nondeleted spaces,
and active approved profile variants. Original upload keys remain owner-only. Pending
attachments remain owner-only. Signed preview URLs expire after five minutes;
previously issued URLs remain bearer capabilities until expiry.

## Retries and atomicity

Post responses include viewer-specific `can_delete`; the feed offers verified
authors a Delete post button with confirmation and removes the card after success.
Deletion works for text, image and legacy link posts. Media references and private
uploads remain intact because uploads can be reused by other posts. Deleted posts
cannot issue new post preview URLs; existing signed URLs last until expiry.

The composer caches completed transfers by selected `File` and retries uncertain
completion without retransferring. Reselect a file to start a new transfer if no
object reached Storage. A post request uses one UUID `submission_id` throughout
retries: the backend returns the saved post for identical content or rejects
changed content with 409. After an uncertain save, retry unchanged or check the
feed before starting a different post.

Post creation, ordered references and the space counter are atomic. File transfers
precede that transaction, so a cancelled/failed post can leave private unattached
assets. Unused file bytes are reclaimed by reference-aware cleanup; see the image pipeline retention
notes. Do not delete Storage object rows directly with SQL.

## Verification

Run backend unit tests and frontend lint, TypeScript, tests and build as described
in the README. An opt-in database integration check is also available:

```sh
cd backend
uv run python scripts/check_post_database.py --run
```

It uses the configured database and an existing verified active profile. It
checks actual post persistence, ordered media, idempotent creation, cursor order,
author-only pending visibility, like/unlike counts, RLS and the media constraint.
Every test change is enclosed in an outer transaction and rolled back, including
counter changes. It creates no Auth accounts or Storage objects and does not test
browser interactions or real image transfers. Apply migrations before running it.

Browser acceptance checks with both apps running:

1. Sign in, open `/submit`, save a text-only post; refresh the feed and confirm it
   persists and changes from pending after automatic screening. Repeat with
   images only and text plus images. Apply the moderation migration and set
   `MODERATION_ENABLED=true` for this check; leave it false when checking pending
   isolation separately from classification.
2. Add multiple images, crop/resize one, discard another edit, reorder attachments
   and submit. Confirm saved images and display order after refresh.
3. Like a visible post, refresh, then click again to unlike and refresh again.
4. Sign out or switch accounts: pending posts and their images must disappear.
   Guests see approved posts but cannot like; unverified users cannot write.
5. Try an empty post, invalid file and oversized file; submission stays blocked.

Shared database deployment on 2026-09-24 was explicitly authorized for this
milestone, including the pending branding migration. Future migrations follow
local feature-branch testing and the normal two-approval merge workflow. Older
code that selects `posts.image_key` must update with this migration.
