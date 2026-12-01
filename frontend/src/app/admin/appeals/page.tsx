"use client";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { getSupabase } from "@/lib/supabase";
import { decideAppeal, getAppeals, reasonLabel, type AdminAppeal } from "@/lib/reports";

const kindText = {
  removal: "The author asks to restore this removed post.",
  dismissal: "A reporter asks to remove this post, which re-screening kept up.",
} as const;

/** One appeal with the post, its reports and the latest automated result. */
function AppealCard({ appeal, onDecided }: { appeal: AdminAppeal; onDecided: () => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function decide(decision: "uphold" | "overturn") {
    if (busy) return;
    setBusy(true); setError("");
    try { await decideAppeal(appeal.id, decision, note.trim()); onDecided(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Unable to save decision."); }
    finally { setBusy(false); }
  }
  const overturnLabel = appeal.kind === "removal" ? "Overturn: restore post" : "Overturn: remove post";
  return <li className="rounded-card border border-border bg-card p-4 text-sm">
    <p className="mb-1 font-semibold text-primary">{kindText[appeal.kind]}</p>
    <p className="mb-2 text-muted-foreground">From {appeal.appellant}: “{appeal.message}”</p>
    <div className="mb-2 rounded border border-border p-3">
      <p className="text-xs text-muted-foreground">{appeal.space_name} · by {appeal.post_author} · now {appeal.post_status}</p>
      <Link href={`/posts/${appeal.post_id}`} className="font-semibold underline-offset-2 hover:underline">{appeal.post_title}</Link>
      {appeal.post_body && <p className="mt-1 whitespace-pre-wrap break-words">{appeal.post_body}</p>}
      {appeal.image_count > 0 && <p className="mt-1 text-xs text-muted-foreground">{appeal.image_count} image(s) — open the post to view.</p>}
    </div>
    <p className="font-semibold">Reports ({appeal.reports.length})</p>
    <ul className="mb-2 list-disc pl-5">
      {appeal.reports.map((r, i) => <li key={i}>{reasonLabel(r.reason)}{r.detail ? ` — “${r.detail}”` : ""} <span className="text-muted-foreground">({r.status})</span></li>)}
    </ul>
    {appeal.latest_check && <p className="mb-2 text-muted-foreground">
      Latest automated result: <strong>{appeal.latest_check.decision}</strong> ({appeal.latest_check.label}, score {appeal.latest_check.score.toFixed(2)}, {appeal.latest_check.policy_version ?? "unknown policy"})
    </p>}
    {appeal.status === "open" ? (appeal.own_appeal ? <p className="text-muted-foreground">This is your own appeal; another admin must decide it.</p> : <>
      <label className="mb-2 grid gap-1">
        <span>Note to the appellant (optional)</span>
        <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} rows={2} className="rounded border border-border bg-background p-2" />
      </label>
      {error && <p role="alert" className="mb-2 text-red-700">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="button" disabled={busy} onClick={() => void decide("uphold")} className="rounded-full border border-border px-3 py-2 disabled:opacity-50">Uphold: keep decision</button>
        <button type="button" disabled={busy} onClick={() => void decide("overturn")} className="rounded-full bg-primary px-3 py-2 text-white disabled:opacity-50">{overturnLabel}</button>
      </div>
    </>) : <p><strong>{appeal.status === "upheld" ? "Upheld" : "Overturned"}</strong>{appeal.decision_note ? ` — ${appeal.decision_note}` : ""}</p>}
  </li>;
}

/** Site admin appeal queue (FR-96). The API returns 404 to anyone who is not an admin. */
export default function AdminAppealsPage() {
  const [tab, setTab] = useState<"open" | "decided">("open");
  const [items, setItems] = useState<AdminAppeal[] | null>(null);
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
        const result = await getAppeals(tab, signal);
        if (active && !signal.aborted) { setItems(result); setError(""); }
      } catch (cause) {
        if (active && !signal.aborted) { setItems(null); setError(cause instanceof Error ? cause.message : "Unable to load appeals."); }
      }
    }
    const { data } = getSupabase().auth.onAuthStateChange(() => {
      queueMicrotask(() => { if (active) void load(); });
    });
    void load();
    return () => { active = false; controller?.abort(); data.subscription.unsubscribe(); };
  }, [tab, reload]);

  return <main className="mx-auto max-w-3xl">
    <Link href="/reports" className="mb-3 inline-block text-sm text-primary underline">← Reports &amp; appeals</Link>
    <h1 className="mb-3 font-serif text-2xl font-bold text-primary">Appeal review</h1>
    <div className="mb-4 flex gap-2 text-sm" role="tablist">
      {(["open", "decided"] as const).map((value) => <button key={value} type="button" role="tab" aria-selected={tab === value}
        onClick={() => { setItems(null); setTab(value); }}
        className={`rounded-full px-3 py-2 ${tab === value ? "bg-primary text-white" : "border border-border"}`}>
        {value === "open" ? "Open" : "Recently decided"}
      </button>)}
    </div>
    {error && <p role="alert" className="text-sm text-red-700">{error === "Not found." ? "This page is for site admins." : error}</p>}
    {!items && !error && <p role="status">Loading…</p>}
    {items && items.length === 0 && <p className="rounded-card border border-border bg-card p-4 text-sm text-muted-foreground">No {tab} appeals.</p>}
    {items && <ul className="grid gap-3">{items.map((appeal) => <AppealCard key={appeal.id} appeal={appeal} onDecided={refresh} />)}</ul>}
  </main>;
}
