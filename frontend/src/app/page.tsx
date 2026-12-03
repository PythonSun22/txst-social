"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import FeedCustomizer from "@/components/posts/FeedCustomizer";
import FeedSortDropdown from "@/components/posts/FeedSortDropdown";
import PostSearch from "@/components/posts/PostSearch";
import SpaceFeed from "@/components/posts/SpaceFeed";
import type { SortOrder } from "@/lib/posts";
import { useSpaces } from "@/components/spaces/SpacesProvider";

export default function Home() {
  const { accountId } = useSpaces();
  return <HomeFeed key={accountId ?? "guest"} />;
}

function HomeFeed() {
  const { spaces, profile, loading, error, reload } = useSpaces();
  const [sort, setSort] = useState<SortOrder>("new");
  const [selected, setSelected] = useState<string[]>(["general"]);

  useEffect(() => {
    if (loading || error) return;
    const allowed = new Set(["general", ...spaces.filter((space) => space.is_following || space.id === profile?.home_college_id).map((space) => space.slug)]);
    setSelected((previous) => {
      const remaining = previous.filter((slug) => allowed.has(slug));
      return remaining.length === previous.length ? previous : remaining.length ? remaining : ["general"];
    });
  }, [spaces, profile?.home_college_id, loading, error]);

  const customized = selected.length !== 1 || selected[0] !== "general";
  return (
    <>
      <section className="feed-intro" aria-labelledby="feed-heading">
        <p className="mb-3 text-[10px] font-bold uppercase tracking-[0.2em] text-[#f2d492]">Texas State · Campus-wide</p>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h1 id="feed-heading" className="font-serif text-5xl font-bold tracking-tight">ForAll<span className="text-[#f2d492]">.</span></h1>
          <FeedSortDropdown value={sort} onChange={setSort} />
        </div>
        <FeedCustomizer spaces={spaces} homeCollegeId={profile?.home_college_id} selected={selected} onApply={setSelected} loading={loading} error={error} onRetry={reload} />
      </section>
      <PostSearch />
      <Link href="/submit" className="mb-5 block rounded-card border border-primary bg-primary px-5 py-4 text-sm font-bold text-white">+ Create Post</Link>
      {loading && customized ? <p role="status">Loading feed preferences…</p>
        : <SpaceFeed space="general" sort={sort} spaces={selected} />}
    </>
  );
}
