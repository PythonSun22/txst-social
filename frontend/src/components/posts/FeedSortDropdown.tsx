"use client";

import type { SortOrder } from "@/lib/posts";

/** FR-61–63: simple text dropdown for feed sorting. */
export default function FeedSortDropdown({ value, onChange }: {
  value: SortOrder;
  onChange: (order: SortOrder) => void;
}) {
  return <div className="relative after:pointer-events-none after:absolute after:inset-x-0 after:bottom-1 after:border-b after:border-white/70 after:content-['']">
    <select aria-label="Sort University posts" value={value}
      onChange={(event) => onChange(event.target.value as SortOrder)}
      className="min-h-9 appearance-none border-0 bg-transparent py-1.5 pl-1 pr-7 text-sm font-bold text-white hover:text-white/80 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white">
      <option value="new" className="bg-card text-foreground">New</option>
      <option value="hot" className="bg-card text-foreground">Hot</option>
      <option value="top" className="bg-card text-foreground">Top</option>
    </select>
    <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      className="pointer-events-none absolute right-1 top-1/2 -translate-y-1/2 text-white">
      <path d="m6 9 6 6 6-6" />
    </svg>
  </div>;
}
