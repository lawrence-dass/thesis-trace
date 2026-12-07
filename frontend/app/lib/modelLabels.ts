// Each model's name as a reader sees it (Ops 30, D-30-1). The one copy: the company report,
// What changed, the provenance footer, the comparison report and the methodology pages all
// read it, so a model is never called two different things. The API sends only the key.
export const MODEL_LABEL: Record<string, string> = {
  piotroski: "Piotroski F-Score",
  altman: "Altman Z-Score",
  beneish: "Beneish M-Score",
  sloan: "Sloan Accruals",
  // Not a published model: ThesisTrace runs a DCF backwards (D-30-2).
  reverse_dcf: "Reverse DCF",
};

/** The model's name, or its key when it has none (never blank). */
export function modelLabel(key: string): string {
  return Object.prototype.hasOwnProperty.call(MODEL_LABEL, key) ? MODEL_LABEL[key] : key;
}
