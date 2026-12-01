import { apiRequest } from "./api";

/** Post reports and appeals (FR-93/96/97). Reporter, author and admin identity come from the session. */
export const reportReasons = [
  { value: "spam", label: "Spam" },
  { value: "harassment", label: "Harassment" },
  { value: "hate", label: "Hate" },
  { value: "violence", label: "Violence" },
  { value: "sexual_content", label: "Sexual content" },
  { value: "misinformation", label: "Misinformation" },
  { value: "other", label: "Other" },
] as const;
export type ReportReason = (typeof reportReasons)[number]["value"];
export type ReportStatus = "open" | "resolved" | "dismissed";

export interface AppealSummary {
  id: string; kind: "removal" | "dismissal"; status: "open" | "upheld" | "overturned";
  message: string; decision_note: string | null; created_at: string; decided_at: string | null;
}
export interface MyReport {
  id: string; post_id: string; post_title: string; reason: ReportReason; detail: string | null;
  status: ReportStatus; resolution_note: string | null; checking: boolean; can_appeal: boolean;
  appeal: AppealSummary | null; created_at: string;
}
export interface MyRemovedPost { post_id: string; title: string; can_appeal: boolean; appeal: AppealSummary | null }
export interface MyReports { reports: MyReport[]; removed_posts: MyRemovedPost[] }

export interface AdminAppeal {
  id: string; kind: "removal" | "dismissal"; status: AppealSummary["status"]; message: string; appellant: string;
  created_at: string; decision_note: string | null; decided_at: string | null;
  post_id: string; post_title: string; post_body: string | null; post_status: string; post_author: string;
  space_name: string; image_count: number; own_appeal: boolean;
  reports: { reason: ReportReason; detail: string | null; status: ReportStatus; resolution_note: string | null; created_at: string }[];
  latest_check: { label: string; score: number; decision: "allow" | "block"; policy_version: string | null; created_at: string } | null;
}

export const reasonLabel = (reason: ReportReason) => reportReasons.find((r) => r.value === reason)?.label ?? reason;

export const reportPost = (postId: string, reason: ReportReason, detail: string) =>
  apiRequest<{ id: string; status: ReportStatus }>(`/posts/${postId}/report`, {
    method: "POST", body: JSON.stringify({ reason, detail: detail || null }),
  });
export const getMyReports = (signal?: AbortSignal) => apiRequest<MyReports>("/reports/mine", { signal });
export const appealPost = (postId: string, message: string) =>
  apiRequest<AppealSummary>(`/posts/${postId}/appeal`, { method: "POST", body: JSON.stringify({ message }) });
/** Non-admins get "Not found."; callers treat any failure as "not an admin". */
export const getAppeals = (status: "open" | "decided", signal?: AbortSignal) =>
  apiRequest<AdminAppeal[]>(`/admin/appeals?status=${status}`, { signal });
export const decideAppeal = (id: string, decision: "uphold" | "overturn", note: string) =>
  apiRequest<AdminAppeal>(`/admin/appeals/${id}/decision`, {
    method: "POST", body: JSON.stringify({ decision, note: note || null }),
  });
