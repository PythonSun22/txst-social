"use client";

import type { SortOrder } from "@/lib/posts";

/** FR-61–63: native dropdown styled as a prominent feed sort button. */
export default function FeedSortDropdown({ value, onChange }: {
  value: SortOrder;
  onChange: (order: SortOrder) => void;
}) {
  return <div className="relative">
    <select aria-label="Sort ForAll posts" value={value}
      onChange={(event) => onChange(event.target.value as SortOrder)}
      className="min-h-9 appearance-none rounded-full border border-[#f2d492] bg-[#f2d492] py-1.5 pl-3 pr-8 text-sm font-bold text-primary shadow-sm transition-colors hover:bg-white focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white">
      <option value="new">Newest first</option>
      <option value="hot">Hot</option>
      <option value="top">Top</option>
    </select>
    <svg aria-hidden="true" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-primary">
      <path d="m6 9 6 6 6-6" />
    </svg>
  </div>;
}
