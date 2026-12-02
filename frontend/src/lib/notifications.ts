import { apiRequest } from "./api";

/** One inbox entry, with counts for a bundle of activity on the same post. */
export interface NotificationItem {
  group_id: string;
  latest_event_id: string;
  kind: "follow" | "post_like" | "post_comment";
  actor_id: string;
  actor_name: string;
  actor_count: number;
  event_count: number;
  post_id: string | null;
  post_title: string | null;
  created_at: string;
  unread: boolean;
}

export interface NotificationInbox {
  items: NotificationItem[];
  unread_count: number;
}

export const getNotifications = (signal: AbortSignal) =>
  apiRequest<NotificationInbox>("/notifications", { signal });

/** Acknowledge the displayed events in one entry, or acknowledge the inbox. */
export const markNotificationsRead = (signal: AbortSignal, eventId?: string) =>
  apiRequest<void>(eventId ? `/notifications/${encodeURIComponent(eventId)}/read` : "/notifications/read", {
    method: "PATCH",
    signal,
  });
