// Hands the page's citation map to every chip (Ops 18b, #207). page.tsx fetches the map
// server-side once and wraps the report in <CitationProvider>. It also records which card
// is open, so opening one closes any other.
//
// Without a provider (a page that never fetched a map), chips still open a card built
// from what they already know, with the filing links (D-18b-3).
"use client";

import { createContext, useContext, useMemo, useState } from "react";
import { EMPTY_CITATION_INDEX, indexCitations, type CitationIndex, type CitationMap } from "./citations";

type CitationContextValue = {
  index: CitationIndex;
  openId: string | null;
  setOpenId: ((id: string | null) => void) | null;
};

const CitationContext = createContext<CitationContextValue>({
  index: EMPTY_CITATION_INDEX,
  openId: null,
  setOpenId: null,
});

export function CitationProvider({ map, children }: { map: CitationMap | null; children: React.ReactNode }) {
  const index = useMemo(() => indexCitations(map), [map]);
  const [openId, setOpenId] = useState<string | null>(null);
  const value = useMemo(() => ({ index, openId, setOpenId }), [index, openId]);
  return <CitationContext.Provider value={value}>{children}</CitationContext.Provider>;
}

export function useCitations(): CitationContextValue {
  return useContext(CitationContext);
}
