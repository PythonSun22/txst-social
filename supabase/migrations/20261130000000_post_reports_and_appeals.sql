-- =========================================================================
-- Post reports, automated re-screening and admin-reviewed appeals
-- (FR-93, FR-96, FR-97, FR-98)
--
-- `reports` (core migration) already records what a student said. This adds:
--   * post_report_checks — the queue of posts waiting for an automated
--     re-screen after a report. One row per post, so many reports about the
--     same post share one job instead of one provider call each.
--   * reports.resolution_note — the explanation the reporter sees.
--   * report_appeals — the human step. A post's author can appeal a removal;
--     a reporter can appeal a dismissal. Site admins (profiles.is_admin, the
--     project creators) decide.
--
-- Report counts alone never remove a post: only a re-screen flag or an admin
-- decision changes posts.status.
-- =========================================================================

-- One queued (or most recent) automated re-screen per reported post. Columns
-- mirror the new-post screening fields on posts: attempts and the lease survive
-- restarts, and only the current claim may record a result.
create table public.post_report_checks (
    post_id          uuid primary key references public.posts(id) on delete cascade,
    requested_at     timestamptz,                         -- null = nothing queued
    attempts         integer not null default 0 check (attempts >= 0),
    next_attempt_at  timestamptz not null default now(),  -- also enforces the cooldown
    claim            uuid,
    lease_until      timestamptz,
    exhausted_at     timestamptz,                         -- retries used up; reporters may appeal
    error            text,
    last_checked_at  timestamptz
);

create index post_report_checks_queue_idx on public.post_report_checks (requested_at)
    where requested_at is not null;

alter table public.post_report_checks enable row level security;

-- Shown to the reporter; the reporter's own words stay in `detail`.
alter table public.reports add column resolution_note text;

create type appeal_kind as enum (
    'removal',    -- the author asks to restore a removed post
    'dismissal'   -- a reporter asks to remove a post the re-screen kept up
);
create type appeal_status as enum ('open', 'upheld', 'overturned');

create table public.report_appeals (
    id             uuid primary key default gen_random_uuid(),
    post_id        uuid not null references public.posts(id) on delete cascade,
    appellant_id   uuid not null references public.profiles(id) on delete cascade,
    kind           appeal_kind not null,
    message        text not null check (char_length(message) between 1 and 1000),
    status         appeal_status not null default 'open',
    decided_by     uuid references public.profiles(id) on delete set null,
    decided_at     timestamptz,
    decision_note  text check (decision_note is null or char_length(decision_note) <= 1000),
    created_at     timestamptz not null default now(),

    -- One appeal per person, post and direction: an admin's answer is final.
    constraint report_appeals_once unique (appellant_id, post_id, kind),
    constraint report_appeals_decided check ((status = 'open') = (decided_at is null))
);

-- The admin queue: open appeals, oldest first.
create index report_appeals_open_idx on public.report_appeals (created_at)
    where status = 'open';

-- Like reports and moderation_checks: no browser policy. FastAPI reads and
-- writes these through the server connection after its own checks.
alter table public.report_appeals enable row level security;
