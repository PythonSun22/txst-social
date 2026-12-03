import { apiRequest } from "./api";
export type SortOrder = "hot" | "new" | "top";
export interface FeedPost {
  id: string; author: string; author_id: string | null; title: string; body: string | null; url: string | null;
  can_delete: boolean;
  author_avatar_upload_id?: string | null;
  type: "text" | "image" | "link";
  status: "pending" | "approved" | "blocked" | "removed";
  moderation_failed: boolean;
  processing_state: string;
  can_retry: boolean;
  created_at: string; like_count: number; comment_count: number; liked: boolean;
  media: { position: number; width: number | null; height: number | null }[];
  space_name: string;
}
export interface FeedPage { items: FeedPost[]; next_cursor: string | null }
export const fetchPosts = (cursor?: string, signal?: AbortSignal, space = "general", sort: SortOrder = "new", spaces?: string[]) => {
  const params = new URLSearchParams({ space, sort });
  spaces?.forEach((slug) => params.append("spaces", slug));
  if(cursor) params.set("cursor", cursor);
  return apiRequest<FeedPage>(`/posts?${params}`, { signal}, true);
};
export const getMyPosts = (signal?: AbortSignal) =>
  apiRequest<FeedPost[]>("/posts/me", { signal });
export const createPost = (payload: { submission_id: string; title: string; body: string | null; image_ids: string[]; space: string; }) =>
    apiRequest<FeedPost>("/posts", { method: "POST", body: JSON.stringify(payload) });
export const getUserPosts = (authorId: string, signal?: AbortSignal) =>
  apiRequest<FeedPost[]>(`/posts/user/${encodeURIComponent(authorId)}`, { signal }, true);
export const fetchPost = (id: string, signal?: AbortSignal) =>
  apiRequest<FeedPost>(`/posts/${id}`, { signal }, true);
export const setPostLike = (id: string, liked: boolean) => apiRequest<{ liked: boolean; like_count: number }>(
  `/posts/${id}/like`, { method: liked ? "PUT" : "DELETE" },
);
export const getPostImage = (id: string, position: number, signal?: AbortSignal) =>
  apiRequest<{ url: string }>(`/posts/${id}/media/${position}/preview?variant=preview`, { signal }, true);
export const deletePost = (id: string) => apiRequest<void>(`/posts/${id}`, { method: "DELETE" });
export const retryPostScreening = (id: string) => apiRequest<FeedPost>(`/posts/${id}/retry-screening`, { method: "POST" });
