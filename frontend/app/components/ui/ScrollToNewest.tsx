"use client";

// A horizontally scrolling year table that opens at its NEWEST column (Story 13.7b).
// At 360px the acquired-brands table showed only FY2020, mostly "not filed", which reads
// as missing data. Re-applied whenever the enclosing <details> opens, because a closed
// accordion has no width to scroll.

import { useEffect, useRef } from "react";

export function ScrollToNewest({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const toNewest = () => {
      el.scrollLeft = el.scrollWidth;
    };
    toNewest();
    const details = el.closest("details");
    details?.addEventListener("toggle", toNewest);
    return () => details?.removeEventListener("toggle", toNewest);
  }, []);

  return (
    <div ref={ref} className={`overflow-x-auto ${className}`}>
      {children}
    </div>
  );
}
