"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { getSupabase } from "@/lib/supabase";
import { appealPost, getAppeals, getMyReports, reasonLabel, type AppealSummary, type MyReports } from "@/lib/reports";

const appealText: Record<AppealSummary["status"], string> = {
  open: "Appeal sent. A site admin will review it.",
  upheld: "A site admin reviewed your appeal and kept the decision.",
  overturned: "A site admin reviewed your appeal and changed the decision.",
};

/** One appeal per decision; the message goes to the site admins (FR-96). */
function AppealBox({ postId, appeal, canAppeal, onSent }: {
  postId: string; appeal: AppealSummary | null; canAppeal: boolean; onSent: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  if (appeal) return <p className="mt-2 text-sm">
    <strong>{appealText[appeal.status]}</strong>
    {appeal.decision_note && <span className="block text-muted-foreground">Admin note: {appeal.decision_note}</span>}
  </p>;
  if (!canAppeal) return null;
  if (!open) return <button type="button" onClick={() => setOpen(true)} className="mt-2 text-sm text-primary underline">Appeal this decision</button>;
  return <form className="mt-2 grid gap-2 text-sm" onSubmit={async (event) => {
    event.preventDefault();
    if (busy || !message.trim()) return;
    setBusy(true); setError("");
    try { await appealPost(postId, message.trim()); onSent(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to send appeal."); }
    finally { setBusy(false); }
  }}>
    <label className="grid gap-1">
      <span>Tell the site admins why this decision should change. You can appeal once.</span>
      <textarea required value={message} onChange={(e) => setMessage(e.target.value)} maxLength={1000} rows={3} className="rounded border border-border bg-background p-2" />
    </label>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    <div className="flex gap-2">
      <button type="submit" disabled={busy} className="rounded-full bg-primary px-3 py-2 text-white disabled:opacity-50">{busy ? "Sending…" : "Send appeal"}</button>
      <button type="button" disabled={busy} onClick={() => setOpen(false)} className="rounded-full border border-border px-3 py-2">Cancel</button>
    </div>
  </form>;
}

const statusText = { open: "Waiting", resolved: "Action taken", dismissed: "No action" } as const;

export default function ReportsPage() {
  const [data, setData] = useState<MyReports | null>(null);
  const [adminOpen, setAdminOpen] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [reload, setReload] = useState(0);
  const refresh = useCallback(() => setReload((n) => n + 1), []);

  useEffect(() => {
    let active = true;
    let controller: AbortController | undefined;
    async function load() {
      controller?.abort(); controller = new AbortController();
      const { signal } = controller;
      try {
        const mine = await getMyReports(signal);
        if (!active || signal.aborted) return;
        setData(mine); setError("");
        // Only admins can read the queue; everyone else gets 404 and sees no link.
        getAppeals("open", signal).then((items) => { if (active && !signal.aborted) setAdminOpen(items.length); })
          .catch(() => { if (active && !signal.aborted) setAdminOpen(null); });
      } catch (cause) {
        if (active && !signal.aborted) { setData(null); setError(cause instanceof Error ? cause.message : "Unable to load reports."); }
      } finally { if (active && !signal.aborted) setLoading(false); }
    }
    const { data: auth } = getSupabase().auth.onAuthStateChange(() => {
      queueMicrotask(() => { if (active) void load(); });
    });
    void load();
    return () => { active = false; controller?.abort(); auth.subscription.unsubscribe(); };
  }, [reload]);

  return <main className="mx-auto max-w-3xl">
    <h1 className="mb-1 font-serif text-2xl font-bold text-primary">Reports &amp; appeals</h1>
    <p className="mb-4 text-sm text-muted-foreground">
      Reported posts are re-checked automatically. If you disagree with the result, you can appeal once and a site admin will decide.
    </p>
    {adminOpen !== null && <Link href="/admin/appeals" className="mb-4 inline-block rounded-full bg-primary px-4 py-2 text-sm font-semibold text-white">
      Review appeals ({adminOpen} open)
    </Link>}
    {loading && <p role="status">Loading…</p>}
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    {data && <>
      {data.removed_posts.length > 0 && <section className="mb-6">
        <h2 className="mb-2 font-semibold">Your removed posts</h2>
        <ul className="grid gap-3">
          {data.removed_posts.map((post) => <li key={post.post_id} className="rounded-card border border-border bg-card p-4">
            <p className="font-semibold">{post.title}</p>
            <p className="text-sm text-muted-foreground">Removed after a report and automatic re-screening. Only you can see it.</p>
            <AppealBox postId={post.post_id} appeal={post.appeal} canAppeal={post.can_appeal} onSent={refresh} />
          </li>)}
        </ul>
      </section>}
      <section>
        <h2 className="mb-2 font-semibold">Posts you reported</h2>
        {data.reports.length === 0 && <p className="rounded-card border border-border bg-card p-4 text-sm text-muted-foreground">You have not reported any posts.</p>}
        <ul className="grid gap-3">
          {data.reports.map((report) => <li key={report.id} className="rounded-card border border-border bg-card p-4">
            <div className="flex flex-wrap items-center gap-2">
              <Link href={`/posts/${report.post_id}`} className="font-semibold text-primary underline-offset-2 hover:underline">{report.post_title}</Link>
              <span className="rounded-full bg-accent/10 px-2 py-1 text-xs font-semibold text-primary">{report.checking ? "Being re-checked" : statusText[report.status]}</span>
            </div>
            <p className="text-sm text-muted-foreground">Reason: {reasonLabel(report.reason)}{report.detail ? ` — “${report.detail}”` : ""}</p>
            {report.resolution_note && <p className="mt-1 text-sm">{report.resolution_note}</p>}
            <AppealBox postId={report.post_id} appeal={report.appeal} canAppeal={report.can_appeal} onSent={refresh} />
          </li>)}
        </ul>
      </section>
    </>}
  </main>;
}
