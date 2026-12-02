-- FR-40/41/50/51/70: keep engagement and its notification in one transaction.
create table public.notifications (
    id uuid primary key default gen_random_uuid(),
    recipient_id uuid not null references public.profiles(id) on delete cascade,
    actor_id uuid not null references public.profiles(id) on delete cascade,
    kind text not null,
    post_id uuid references public.posts(id) on delete cascade,
    comment_id uuid references public.comments(id) on delete cascade,
    group_id uuid not null,
    created_at timestamptz not null default clock_timestamp(),
    read_at timestamptz,
    constraint notifications_no_self check (recipient_id <> actor_id),
    constraint notifications_target check (
        (kind = 'follow' and post_id is null and comment_id is null)
        or (kind = 'post_like' and post_id is not null and comment_id is null)
        or (kind = 'post_comment' and post_id is not null and comment_id is not null)
    )
);

alter table public.notifications enable row level security;
revoke all on public.notifications from public, anon, authenticated;

-- Preserve event identity across unlike/relike and unfollow/refollow.
create unique index notifications_follow_once_idx
    on public.notifications (recipient_id, actor_id) where kind = 'follow';
create unique index notifications_like_once_idx
    on public.notifications (post_id, actor_id) where kind = 'post_like';
create unique index notifications_comment_once_idx
    on public.notifications (comment_id) where comment_id is not null;
create index notifications_post_activity_idx
    on public.notifications (post_id, kind, created_at desc) where post_id is not null;
create index notifications_inbox_idx
    on public.notifications (recipient_id, group_id, created_at desc, id desc);
create index notifications_actor_idx on public.notifications (actor_id);

create function public.record_engagement_notification() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
    event_id uuid := gen_random_uuid();
    recipient uuid;
    actor uuid;
    event_kind text;
    target_post uuid;
    target_comment uuid;
    event_time timestamptz;
    bundle uuid;
begin
    if tg_table_name = 'user_follows' then
        recipient := new.followed_id;
        actor := new.follower_id;
        event_kind := 'follow';
    else
        target_post := new.post_id;
        if tg_table_name = 'comments' then
            if new.status <> 'approved' or new.deleted_at is not null then
                return new;
            end if;
            actor := new.author_id;
            target_comment := new.id;
            event_kind := 'post_comment';
        else
            actor := new.user_id;
            event_kind := 'post_like';
        end if;

        -- Serialize group assignment on the post row that FastAPI also locks.
        select p.author_id into recipient
        from public.posts p join public.spaces s on s.id = p.space_id
        where p.id = target_post and p.status = 'approved'
            and p.deleted_at is null and s.deleted_at is null
        for no key update of p;
    end if;

    if recipient is null or actor is null or recipient = actor then
        return new;
    end if;

    event_time := clock_timestamp();
    if target_post is not null and exists (
        select 1 from public.notifications
        where post_id = target_post and kind = event_kind
        limit 1 offset 2
    ) then
        -- A bundle keeps the same key even when its original event is hidden.
        select group_id into bundle from public.notifications
        where post_id = target_post and kind = event_kind
            and created_at >= date_trunc('hour', event_time, 'UTC')
            and id <> group_id
        order by created_at desc
        limit 1;
        -- The first bundled event needs a key distinct from its event ID.
        bundle := coalesce(bundle, gen_random_uuid());
    end if;

    insert into public.notifications
        (id, recipient_id, actor_id, kind, post_id, comment_id, group_id, created_at)
    values
        (event_id, recipient, actor, event_kind, target_post, target_comment,
         coalesce(bundle, event_id), event_time)
    on conflict do nothing;
    return new;
end;
$$;

revoke all on function public.record_engagement_notification() from public, anon, authenticated;

create trigger notify_student_follow after insert on public.user_follows
    for each row execute function public.record_engagement_notification();
create trigger notify_post_like after insert on public.post_likes
    for each row execute function public.record_engagement_notification();
create trigger notify_post_comment after insert on public.comments
    for each row execute function public.record_engagement_notification();
