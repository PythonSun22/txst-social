"use client";
import { useState } from "react";
import Link from "next/link";
import { reportPost, reportReasons, type ReportReason } from "@/lib/reports";

/**
 * Inline report form under a post card (FR-97). Reporting does not hide the
 * post; it queues an automated re-screen whose result appears on /reports.
 *
 * @param postId - The approved post being reported.
 * @param onClose - Hides the form without reporting.
 */
export default function ReportPostForm({ postId, onClose }: { postId: string; onClose: () => void }) {
  const [reason, setReason] = useState<ReportReason>("harassment");
  const [detail, setDetail] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy) return;
    setBusy(true); setError("");
    try {
      await reportPost(postId, reason, detail.trim());
      setSent(true);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to send report.");
    } finally { setBusy(false); }
  }

  if (sent) return <p role="status" className="mt-3 text-sm">
    Thanks. The post will be re-checked automatically. Follow the result on <Link href="/reports" className="text-primary underline">Reports &amp; appeals</Link>.
  </p>;

  return <form onSubmit={submit} className="mt-3 grid gap-2 rounded-card border border-border p-3 text-sm" aria-label="Report post">
    <label className="grid gap-1">
      <span className="font-semibold">Why are you reporting this post?</span>
      <select value={reason} onChange={(e) => setReason(e.target.value as ReportReason)} className="rounded border border-border bg-background p-2">
        {reportReasons.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
      </select>
    </label>
    <label className="grid gap-1">
      <span>Details (optional)</span>
      <textarea value={detail} onChange={(e) => setDetail(e.target.value)} maxLength={500} rows={2} className="rounded border border-border bg-background p-2" />
    </label>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    <div className="flex gap-2">
      <button type="submit" disabled={busy} className="rounded-full bg-primary px-3 py-2 text-white disabled:opacity-50">{busy ? "Sending…" : "Send report"}</button>
      <button type="button" disabled={busy} onClick={onClose} className="rounded-full border border-border px-3 py-2">Cancel</button>
    </div>
  </form>;
}
