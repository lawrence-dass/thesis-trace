/** Keep the card inside the viewport even when its chip is at a table's edge. */
export function citationPosition(
  anchor: { left: number; top: number; bottom: number },
  card: { width: number; height: number },
  viewport: { width: number; height: number },
) {
  const margin = 12;
  const below = anchor.bottom + 8;
  const preferredTop = below + card.height <= viewport.height - margin
    ? below : anchor.top - card.height - 8;
  return {
    left: Math.max(margin, Math.min(anchor.left, viewport.width - card.width - margin)),
    top: Math.max(margin, Math.min(preferredTop, viewport.height - card.height - margin)),
  };
}
