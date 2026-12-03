"use client";

import { useRef, useState } from "react";
import type { Space } from "@/lib/spaces";

/** Choose General, the main college and followed spaces; Apply commits the draft. */
export default function FeedCustomizer({ spaces, homeCollegeId, selected, onApply, loading, error, onRetry }: {
  spaces: Space[];
  homeCollegeId?: string | null;
  selected: string[];
  onApply: (slugs: string[]) => void;
  loading: boolean;
  error: string;
  onRetry: () => void;
}) {
  const dropdown = useRef<HTMLDetailsElement>(null);
  const [draft, setDraft] = useState(selected);
  const followed = spaces.filter((space) => space.is_following || space.id === homeCollegeId);
  const available = new Set(["general", ...followed.map((space) => space.slug)]);
  const currentDraft = draft.filter((slug) => available.has(slug));
  const groups = [
    { title: "Spaces", items: [{ slug: "general", name: "General" }, ...followed.filter((space) => space.kind === "community")] },
    { title: "Colleges", items: followed.filter((space) => space.kind === "college") },
  ];

  function apply(slugs: string[]) {
    onApply([...new Set(slugs)].sort());
    if (dropdown.current) dropdown.current.open = false;
  }

  return <details ref={dropdown} className="relative mt-4 text-sm" onKeyDown={(event) => {
    if (event.key === "Escape" && dropdown.current) {
      dropdown.current.open = false;
      dropdown.current.querySelector("summary")?.focus();
    }
  }}>
    <summary onClick={() => setDraft(selected)} className="inline-flex min-h-11 cursor-pointer list-none items-center gap-3 rounded-full border border-white/50 bg-white/10 px-4 py-2 font-bold text-white hover:bg-white/20 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white [&::-webkit-details-marker]:hidden">
      Customize your feed
      <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="m6 9 6 6 6-6" /></svg>
    </summary>
    <div className="absolute left-0 top-full z-20 mt-2 w-80 max-w-[calc(100vw-4rem)] rounded-2xl border border-border bg-card p-4 text-foreground shadow-xl">
      <p className="mb-3 text-sm text-muted-foreground">Combine General, your main college, and spaces you follow.</p>
      {loading && <p role="status" className="mb-3">Loading followed spaces…</p>}
      {error && <p role="alert" className="mb-3 text-red-700">{error} <button type="button" onClick={onRetry} className="underline">Retry</button></p>}
      <div className="max-h-64 space-y-4 overflow-y-auto">
        {groups.map((group) => <fieldset key={group.title}>
          <legend className="mb-1 font-bold text-primary">{group.title}</legend>
          {group.items.map((space) => <label key={space.slug} className="flex min-h-11 cursor-pointer items-center gap-3 rounded-lg px-2 py-2 hover:bg-muted">
            <input type="checkbox" checked={currentDraft.includes(space.slug)} disabled={loading || !!error}
              onChange={(event) => setDraft((current) => event.target.checked ? [...current, space.slug] : current.filter((slug) => slug !== space.slug))}
              className="h-4 w-4 shrink-0 accent-primary" />
            <span className="break-words">{space.name}</span>
          </label>)}
          {!group.items.length && <p className="px-2 py-2 text-muted-foreground">No followed colleges yet.</p>}
        </fieldset>)}
      </div>
      <div className="mt-4 flex items-center justify-between gap-3 border-t border-border pt-3">
        <button type="button" onClick={() => apply(["general"])} className="min-h-11 rounded-full px-2 font-semibold text-primary hover:underline">Reset to General</button>
        <button type="button" disabled={!currentDraft.length || loading || !!error} onClick={() => apply(currentDraft)}
          className="min-h-11 rounded-full bg-primary px-5 py-2 font-bold text-white hover:bg-primary/90 disabled:opacity-50">Apply</button>
      </div>
    </div>
  </details>;
}
