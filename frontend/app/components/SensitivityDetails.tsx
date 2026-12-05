"use client";

// The analyst layer of the price card (Ops 9, AC 11): a native <details>, so keyboard
// operation, focus and the expanded state for screen readers come from the element
// itself. CLOSED by default and never persisted — the card is for anyone, and the
// grid is one click away rather than in the way.
//
// Two behaviours need the browser, which is why this one piece is a client component
// while its contents stay server-rendered children:
//   * a `#sensitivity` link opens it, so the grid can be cited directly;
//   * opening it low on the screen brings its header up, because content appearing
//     out of sight reads as nothing happening. Instant under reduced motion.

import { useEffect, useRef } from "react";

export const SENSITIVITY_ANCHOR = "sensitivity";

/** Whether opening should scroll, and by how much. Pure, so the rule is testable:
 *  only when the header sits in the lower 40% of the viewport. */
export function scrollOffsetOnOpen(headerTop: number, viewportHeight: number, margin = 80): number | null {
  return headerTop > viewportHeight * 0.6 ? headerTop - margin : null;
}

export function SensitivityDetails({
  title,
  teaser,
  children,
  // Story 13.7b reuses this accordion on the same page; ids must stay unique.
  anchor = SENSITIVITY_ANCHOR,
}: {
  title: string;
  teaser: string;
  children: React.ReactNode;
  anchor?: string;
}) {
  const ref = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const openFromHash = () => {
      if (window.location.hash === `#${anchor}`) el.open = true;
    };
    openFromHash();
    window.addEventListener("hashchange", openFromHash);
    return () => window.removeEventListener("hashchange", openFromHash);
  }, [anchor]);

  const onToggle = () => {
    const el = ref.current;
    if (!el || !el.open) return;
    const offset = scrollOffsetOnOpen(el.getBoundingClientRect().top, window.innerHeight);
    if (offset === null) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollBy({ top: offset, behavior: reduce ? "auto" : "smooth" });
  };

  return (
    <details
      ref={ref}
      id={anchor}
      onToggle={onToggle}
      className="group -mx-5 -mb-5 border-t border-[var(--color-border)]"
    >
      <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3.5 px-5 py-3 select-none hover:bg-[var(--color-canvas)] focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-[var(--color-brand-500)] group-open:border-b group-open:border-[var(--color-border)] [&::-webkit-details-marker]:hidden">
        <span
          aria-hidden="true"
          className="grid h-[22px] w-[22px] flex-none place-items-center rounded-[3px] border border-[var(--color-border)] text-[var(--color-brand-link)] transition-transform group-open:rotate-90 motion-reduce:transition-none"
        >
          ›
        </span>
        <span className="flex min-w-0 flex-col gap-0.5">
          <span className="text-label font-semibold text-[var(--color-ink)]">{title}</span>
          <span className="text-caption text-[var(--color-ink-muted)]">{teaser}</span>
        </span>
        <span aria-hidden="true" className="ml-auto hidden flex-none text-caption whitespace-nowrap text-[var(--color-brand-link)] sm:inline">
          <span className="group-open:hidden">Show details</span>
          <span className="hidden group-open:inline">Hide details</span>
        </span>
      </summary>
      <div className="space-y-4 px-5 pt-4 pb-5">{children}</div>
    </details>
  );
}
