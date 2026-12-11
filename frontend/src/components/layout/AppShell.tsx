"use client";

import Image from "next/image";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import SpacesSidebar from "@/components/spaces/SpacesSidebar";
import CollegesSidebar from "@/components/spaces/CollegesSidebar";

export default function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  if (pathname === "/spaces") return <main className="w-full px-4 py-8 sm:px-6 lg:px-8">{children}</main>;
  const isUniversityFeed = pathname === "/";
  const showSidebar = isUniversityFeed || pathname === "/search/posts";
  const isSpaceFeed = pathname.startsWith("/colleges/") || (pathname.startsWith("/spaces/") && pathname !== "/spaces/create");
  if (!showSidebar) return <main className={`mx-auto w-full ${isSpaceFeed ? "max-w-3xl" : "max-w-2xl"} px-4 py-5`}>{children}</main>;
  // Equal outer columns keep the feed centered in the viewport, independently of the sidebar.
  return <div className={`${isUniversityFeed ? "university-layout " : ""}grid w-full items-start gap-y-6 py-5 feed-wide:grid-cols-[minmax(0,1fr)_48rem_minmax(0,1fr)] feed-wide:gap-x-6 feed-wide:px-4`}>
    <div className={`mx-auto w-full max-w-3xl px-4 feed-wide:sticky feed-wide:top-28 feed-wide:col-start-1 feed-wide:row-start-1 feed-wide:mx-0 feed-wide:max-w-56 feed-wide:justify-self-start feed-wide:px-0 ${isUniversityFeed ? "feed-wide:flex feed-wide:h-[calc(100dvh-8rem)] feed-wide:flex-col feed-wide:gap-4 feed-wide:[&>aside]:relative feed-wide:[&>aside]:z-10" : ""}`}>
      <SpacesSidebar />
      {isUniversityFeed && (
        <Image
          src="/boko/boko.png"
          alt="Boko, the Texas State bobcat mascot"
          width={1199}
          height={1312}
          sizes="224px"
          className="pointer-events-none relative z-0 mt-auto hidden h-auto max-h-[34dvh] w-56 max-w-full shrink-0 object-contain object-left-bottom feed-wide:block"
        />
      )}
    </div>
    <main className={`row-start-3 mx-auto min-w-0 w-full max-w-3xl px-4 feed-wide:col-start-2 feed-wide:row-start-1 ${isUniversityFeed ? "feed-wide:z-10" : ""}`}>{children}</main>
    <div className={`row-start-2 mx-auto w-full max-w-3xl px-4 feed-wide:sticky feed-wide:top-28 feed-wide:col-start-3 feed-wide:row-start-1 feed-wide:mx-0 feed-wide:max-w-64 feed-wide:justify-self-end feed-wide:px-0 ${isUniversityFeed ? "feed-wide:z-10" : ""}`}>
      <CollegesSidebar />
    </div>
  </div>;
}
