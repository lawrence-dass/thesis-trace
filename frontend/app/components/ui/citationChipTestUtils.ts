// Test helper (Ops 18b): a citation chip is a button whose filing link lives in the card
// it opens. Opens each chip under `root`, reads the card's main link, closes it again,
// and returns [chip text, href], the same pair the render tests asserted on the old <a>.
// With no CitationProvider the main link is the filing's folder, as the chip used to be.
import { fireEvent } from "@testing-library/react";

export function chipButtons(root: ParentNode | null | undefined): HTMLButtonElement[] {
  return [...(root?.querySelectorAll<HTMLButtonElement>('button[aria-haspopup="dialog"]') ?? [])];
}

export function chipCitations(root: ParentNode | null | undefined): [string, string | null][] {
  return chipButtons(root).map((chip) => {
    fireEvent.click(chip);
    const card = document.getElementById(chip.getAttribute("aria-controls") ?? "");
    const href = card?.querySelector("a")?.getAttribute("href") ?? null;
    fireEvent.click(chip);
    return [(chip.textContent ?? "").replace("▾", ""), href];
  });
}
