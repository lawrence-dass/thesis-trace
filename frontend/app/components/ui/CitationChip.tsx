// Provenance citation (AD-19; PRD UJ-1/UJ-2's core differentiator). Outlined and
// transparent rather than filled, so it reads as a reference/footnote and never competes
// visually with the tri-state signal palette (DESIGN.md Components — Citation chip).
//
// Ops 18b (#207): the chip is a button that opens a citation card: what the figure is,
// the tag it was filed as, the filing, and a link to the filing's MAIN document (the SEC
// Inline XBRL viewer when EDGAR flags it) with the folder kept as "All files". The card's
// content is decided in ./citations.ts; this file only renders it and handles focus.
// A real <button>, like Term's, so Enter/Space open it for free.
"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { citationCard, isDerivedCitation } from "./citations";
import { useCitations } from "./CitationContext";
import { ExternalLinkIcon } from "./icons";
import { citationPosition } from "./citationPosition";

export function CitationChip({
  cik,
  accessionNumber,
  canonicalConcept,
  fiscalYear,
  derivation = null,
  label,
}: {
  cik: string;
  accessionNumber: string;
  canonicalConcept: string;
  fiscalYear: number;
  /** A readable name for the concept (Ops 14); without one the chip prints the key. */
  label?: string;
  /**
   * null when the figure is a filed XBRL tag in this accession. When set, the
   * figure was COMPUTED from other canonical facts — the filing is the correct
   * provenance root (same balance-sheet date) but states no such line item, so
   * the chip must say so rather than implying it was filed (FR-8, AD-19).
   */
  derivation?: string | null;
}) {
  const { index, openId, setOpenId } = useCitations();
  const id = useId();
  const [localOpen, setLocalOpen] = useState(false);
  const open = setOpenId ? openId === id : localOpen;
  const setOpen = (next: boolean) => (setOpenId ? setOpenId(next ? id : null) : setLocalOpen(next));

  const wrapperRef = useRef<HTMLSpanElement>(null);
  const chipRef = useRef<HTMLButtonElement>(null);
  const cardRef = useRef<HTMLSpanElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  const cardId = `${id}-card`;

  // A company page carries ~900 chips; only the open one builds its card.
  const citation = { cik, accessionNumber, canonicalConcept, fiscalYear, derivation, label };
  const isDerived = isDerivedCitation(index, citation);
  const card = open ? citationCard(index, citation) : null;

  function close(returnFocus: boolean) {
    setOpen(false);
    if (returnFocus) chipRef.current?.focus();
  }

  useLayoutEffect(() => {
    if (!open) return;
    function position() {
      if (!chipRef.current || !cardRef.current) return;
      const point = citationPosition(chipRef.current.getBoundingClientRect(), cardRef.current.getBoundingClientRect(),
        { width: window.innerWidth, height: window.innerHeight });
      cardRef.current.style.left = `${point.left}px`;
      cardRef.current.style.top = `${point.top}px`;
    }
    position();
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, true);
    return () => {
      window.removeEventListener("resize", position);
      window.removeEventListener("scroll", position, true);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") close(true);
    }
    function onPointer(e: MouseEvent) {
      if (!wrapperRef.current?.contains(e.target as Node) && !cardRef.current?.contains(e.target as Node)) close(false);
    }
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onPointer);
    };
    // close/setOpen are recreated each render; the listeners only need `open`.
  }, [open]);

  return (
    // max-w-full + flex-wrap (Ops 29): a chip wider than its space wraps its parts onto a
    // second line rather than sticking out of its card (a 260 px chip in a 230 px phone
    // card). Where it fits, which is everywhere above a phone, nothing changes.
    <span ref={wrapperRef} className="relative inline-block max-w-full">
      <button
        ref={chipRef}
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls={cardId}
        aria-haspopup="dialog"
        style={{ font: "inherit" }}
        className="inline-flex max-w-full flex-wrap items-center gap-1 rounded-[var(--radius-chip)] border border-[var(--color-border)] bg-transparent px-2 py-0.5 text-[var(--text-caption)] text-[var(--color-ink-faint)] transition-colors hover:border-[var(--color-border-strong)] hover:text-[var(--color-ink-muted)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--color-brand-link)] aria-expanded:border-[var(--color-border-strong)] aria-expanded:text-[var(--color-ink)]"
      >
        <span>{label ?? canonicalConcept}</span>
        {label ? <span aria-hidden>·</span> : null}
        <span className="font-mono tabular-nums">FY{fiscalYear}</span>
        {isDerived ? (
          // Story 11.2: uppercase, matching Badge's terminal-precision typography.
          <span className="rounded-[var(--radius-chip)] bg-[var(--color-signal-caveat-bg)] px-1 uppercase tracking-[var(--tracking-label)] text-[var(--color-signal-caveat)]">
            derived
          </span>
        ) : null}
        <span aria-hidden className="text-[0.6rem]">▾</span>
      </button>
      {card ? createPortal(
        <span
          ref={cardRef}
          id={cardId}
          role="dialog"
          aria-label={`Citation: ${card.heading}`}
          className="fixed left-3 top-3 z-50 block max-h-[calc(100vh-24px)] w-[min(440px,calc(100vw-24px))] overflow-y-auto rounded-md border border-[var(--color-border-strong)] bg-[var(--color-surface)] p-4 text-left text-[0.8rem] normal-case leading-relaxed tracking-normal text-[var(--color-ink-muted)] shadow-xl"
        >
          <span className="mb-1 flex items-start justify-between gap-2">
            <span className="min-w-0 break-words text-[0.9rem] font-semibold text-[var(--color-ink)]">{card.heading}</span>
            <button
              ref={closeRef}
              type="button"
              aria-label="Close"
              onClick={() => close(true)}
              className="cursor-pointer rounded border-0 bg-transparent px-1 leading-none text-[var(--color-ink-faint)] hover:text-[var(--color-ink)]"
            >
              ✕
            </button>
          </span>
          {card.value ? (
            <span className="mb-2 block break-all font-mono text-base tabular-nums text-[var(--color-ink)]">{card.value}</span>
          ) : null}
          {card.derivationLabel ? (
            <span className="mb-2 block border-l-2 border-[var(--color-signal-caveat)] py-1 pl-2">
              Computed by ThesisTrace, not a line in the filing:{" "}
              <b className="text-[var(--color-ink)]">{card.derivationLabel}</b>.
            </span>
          ) : null}
          {card.inputs.length ? (
            <span className="mb-3 block">
              {card.inputs.map((input) => (
                <span
                  key={input.concept}
                  className="flex flex-wrap justify-between gap-2 border-b border-dashed border-[var(--color-border)] py-1"
                >
                  <span className="min-w-0">
                    {input.label}
                    {input.derived ? <span className="ml-1 uppercase text-[var(--color-signal-caveat)]">derived</span> : null}
                    {input.sourceTag ? (
                      <code className="block break-all text-[0.72rem] text-[var(--color-ink-faint)]">{input.sourceTag}</code>
                    ) : null}
                  </span>
                  <span className="max-w-full break-all font-mono tabular-nums">
                    {input.missing
                      ? "not in the current facts"
                      : input.value
                        ? `${input.negated ? "− " : ""}${input.value}`
                        : "see the filing"}
                  </span>
                </span>
              ))}
            </span>
          ) : null}
          <span className="mb-3 grid grid-cols-[88px_minmax(0,1fr)] gap-x-2.5 gap-y-1">
            {card.sourceTag ? (
              <>
                <span className="text-[var(--color-ink-faint)]">Filed as</span>
                <code className="break-all text-[var(--color-ink)]">{card.sourceTag}</code>
              </>
            ) : null}
            {card.filedIn ? (
              <>
                <span className="text-[var(--color-ink-faint)]">{isDerived ? "Inputs from" : "In"}</span>
                <span>{card.filedIn}</span>
              </>
            ) : null}
            <span className="text-[var(--color-ink-faint)]">Accession</span>
            <span className="break-all font-mono">{card.accessionNumber}</span>
          </span>
          {card.notes
            .filter((n) => n.kind !== "inline")
            .map((n) => (
              <span key={n.kind} className="mb-3 block border-l-2 border-[var(--color-signal-caveat)] py-1 pl-2">
                {n.text}
              </span>
            ))}
          <a
            href={card.documentUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1 rounded bg-[var(--color-brand-action)] px-3 py-1.5 font-semibold text-white no-underline hover:bg-[var(--color-brand-action-hover)]"
          >
            {card.documentLabel.replace(" ↗", "")}
            <ExternalLinkIcon className="h-3 w-3 flex-shrink-0" />
          </a>
          {card.notes
            .filter((n) => n.kind === "inline")
            .map((n) => (
              <span key={n.kind} className="mt-1 block text-[0.7rem] text-[var(--color-ink-faint)]">
                {n.text}
              </span>
            ))}
          {card.folderUrl ? (
            <a
              href={card.folderUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-2 block text-[0.76rem] text-[var(--color-brand-link)]"
            >
              All files in this filing ↗
            </a>
          ) : null}
        </span>, document.body,
      ) : null}
    </span>
  );
}
