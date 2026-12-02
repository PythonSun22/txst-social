"use client";

import Link from "next/link";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  getNotifications,
  markNotificationsRead,
  type NotificationInbox,
  type NotificationItem,
} from "@/lib/notifications";

const refreshInterval = 30_000;
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

function notificationText(item: NotificationItem): string {
  const { actor_name: name, actor_count: people, event_count: events } = item;
  const subject = people > 1 ? `${name} and ${people - 1} ${people === 2 ? "other" : "others"}` : name;
  switch (item.kind) {
    case "follow":
      return `${subject} followed you`;
    case "post_like":
      return `${subject} liked your post`;
    case "post_comment":
      return people === 1 && events > 1
        ? `${subject} left ${events} comments on your post`
        : `${subject} commented on your post`;
  }
}

function notificationLink(item: NotificationItem): string {
  if (item.kind === "follow") return `/profile/${item.actor_id}`;
  return `/posts/${item.post_id}${item.kind === "post_comment" ? "#comments" : ""}`;
}

/** The navbar keys this component by account so every inbox starts with fresh state. */
export default function NotificationBell({ signedIn }: { signedIn: boolean }) {
  const panelId = useId();
  const container = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const inboxRequest = useRef<AbortController | null>(null);
  const readRequests = useRef(new Set<AbortController>());
  const [open, setOpen] = useState(false);
  const [inbox, setInbox] = useState<NotificationInbox | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [readFailed, setReadFailed] = useState(false);
  const [saving, setSaving] = useState(false);

  const refresh = useCallback(async () => {
    if (!signedIn || readRequests.current.size > 0) return;
    inboxRequest.current?.abort();
    const request = new AbortController();
    inboxRequest.current = request;
    try {
      const data = await getNotifications(request.signal);
      if (!request.signal.aborted) {
        setInbox(data);
        setLoadFailed(false);
      }
    } catch {
      if (!request.signal.aborted) setLoadFailed(true);
    }
  }, [signedIn]);

  useEffect(() => {
    if (!signedIn) return;
    function refreshWhenVisible() {
      if (document.visibilityState === "visible") void refresh();
    }
    refreshWhenVisible();
    const interval = window.setInterval(refreshWhenVisible, refreshInterval);
    document.addEventListener("visibilitychange", refreshWhenVisible);
    const pendingReads = readRequests.current;
    return () => {
      window.clearInterval(interval);
      document.removeEventListener("visibilitychange", refreshWhenVisible);
      inboxRequest.current?.abort();
      pendingReads.forEach((request) => request.abort());
      pendingReads.clear();
    };
  }, [refresh, signedIn]);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: PointerEvent) {
      if (event.target instanceof Node && !container.current?.contains(event.target)) setOpen(false);
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        trigger.current?.focus();
      }
    }
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  async function acknowledge(eventId?: string) {
    inboxRequest.current?.abort();
    const request = new AbortController();
    readRequests.current.add(request);
    setSaving(true);
    setReadFailed(false);
    try {
      await markNotificationsRead(request.signal, eventId);
    } catch {
      if (!request.signal.aborted) setReadFailed(true);
    } finally {
      readRequests.current.delete(request);
      if (!request.signal.aborted && readRequests.current.size === 0) {
        setSaving(false);
        void refresh();
      }
    }
  }

  const unread = inbox?.unread_count ?? 0;
  return (
    <div ref={container}>
      <button
        ref={trigger}
        type="button"
        aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
        aria-expanded={open}
        aria-controls={panelId}
        title="Notifications"
        className="relative flex h-9 w-9 items-center justify-center rounded-xl border border-border bg-card text-primary transition-colors hover:bg-muted aria-expanded:bg-muted"
        onClick={() => {
          if (!open) void refresh();
          setOpen(!open);
        }}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M18 8a6 6 0 0 0-12 0c0 6-3 7-3 9h18c0-2-3-3-3-9M10 21h4" />
        </svg>
        {unread > 0 && (
          <span aria-hidden="true" className="absolute -top-2 -right-2 min-w-5 rounded-full bg-primary px-1 text-[10px] leading-5 font-bold text-white ring-2 ring-background">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>

      <section
        id={panelId}
        aria-label="Notifications"
        hidden={!open}
        className="absolute top-full right-0 z-50 mt-3 w-[min(22rem,calc(100vw-2rem))] overflow-hidden rounded-card border border-border border-t-4 border-t-accent bg-card shadow-xl"
      >
        <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
          <h2 className="font-serif text-lg font-bold text-primary">Notifications</h2>
          {unread > 0 && (
            <button type="button" disabled={saving} onClick={() => void acknowledge()} className="shrink-0 text-xs font-bold text-primary underline-offset-4 hover:underline disabled:opacity-50">
              Mark all as read
            </button>
          )}
        </div>
        {!signedIn && <p className="px-4 py-5 text-sm text-muted-foreground">Log in to see your notifications.</p>}
        {signedIn && !inbox && !loadFailed && <p role="status" className="px-4 py-5 text-sm text-muted-foreground">Loading notifications…</p>}
        {loadFailed && (
          <p role="status" className="px-4 py-4 text-sm text-muted-foreground">
            Couldn’t load notifications.{" "}
            <button type="button" onClick={() => void refresh()} className="font-semibold text-primary underline">Try again</button>
          </p>
        )}
        {readFailed && <p role="status" className="px-4 py-2 text-sm text-muted-foreground">Couldn’t mark notifications as read.</p>}
        {!loadFailed && inbox?.items.length === 0 && <p className="px-4 py-5 text-sm text-muted-foreground">You’re all caught up.</p>}
        {inbox && inbox.items.length > 0 && (
          <ul className="max-h-[55vh] divide-y divide-border overflow-y-auto overscroll-contain">
            {inbox.items.map((item) => (
              <li key={item.group_id}>
                <Link
                  href={notificationLink(item)}
                  className={`flex items-start gap-3 px-4 py-3 text-sm hover:bg-muted ${item.unread ? "bg-secondary/50" : ""}`}
                  onClick={() => {
                    if (item.unread) void acknowledge(item.latest_event_id);
                    setOpen(false);
                  }}
                >
                  <span aria-hidden="true" className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${item.unread ? "bg-primary" : ""}`} />
                  <span className="min-w-0">
                    <span className={`block wrap-anywhere text-foreground ${item.unread ? "font-bold" : ""}`}>
                      {item.unread && <span className="sr-only">Unread. </span>}
                      {notificationText(item)}
                    </span>
                    {item.post_title && <span className="block truncate text-muted-foreground">{item.post_title}</span>}
                    <time dateTime={item.created_at} className="mt-1 block text-xs text-muted-foreground">
                      {dateFormat.format(new Date(item.created_at))}
                    </time>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
