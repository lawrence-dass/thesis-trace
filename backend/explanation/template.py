"""Deterministic, cited explanation templates (FR-12, AD-7).

Explanation text is generated directly from already-computed scores/facts — no LLM
in the loop. Every sentence is grounded; provenance citations are attached from the
signals' provenance. An ungroundable statement is simply not produced (AD-19).
"""

from __future__ import annotations

from dataclasses import dataclass

from api.schemas import CompanyOverviewOut, LensScoreOut
from explanation.signal_labels import signal_label
from formulas.engine import load_spec

MODEL_TITLE = {
    "piotroski": "Piotroski F-Score",
    "altman": "Altman Z-Score",
    "beneish": "Beneish M-Score",
    "sloan": "Sloan accruals ratio",
}


@dataclass
class LensExplanation:
    model: str
    #: One explanation per (model, fiscal_year) — a filer with N scored years
    #: produces N explanations per model, not one. Without this field the API
    #: response is ambiguous whenever more than one year is rendered for a
    #: model, which every report page does (FR-10's expandable card list is
    #: per fiscal year, not just the latest).
    fiscal_year: int
    text: str
    citations: list[str]  # accession numbers cited


def _signal_kind(formula_version: str) -> str | None:
    """The run's own spec says whether its signals are met-or-not (Ops 12).

    A missing spec or field returns None, and the caller then uses the neutral
    component wording. Not knowing must never produce a claim that something was met.
    """
    try:
        return load_spec(formula_version).signal_kind
    except FileNotFoundError:
        return None


def _lens_sentences(lens: LensScoreOut) -> tuple[str, list[str]]:
    title = MODEL_TITLE.get(lens.model, lens.model)
    citations: list[str] = []

    if lens.applicability == "excluded_out_of_scope":
        return (f"{title} is not applicable to this company (out of the model's valid sector scope).", citations)

    parts: list[str] = []
    if lens.display_value is not None:
        band = f" — classified {lens.band_label}" if lens.band_label else ""
        # The headline's own string (Ops 11), not a second formatting of the float.
        parts.append(f"{title} for FY{lens.fiscal_year} is {lens.display_value}{band}.")
    elif lens.score_range is not None:
        # Ops 37: an incomplete year states its bounds, never its lower bound alone.
        r = lens.score_range
        tests = "signal" if r.unavailable == 1 else "signals"
        resolve = "resolves" if r.unavailable == 1 else "resolve"
        band = (
            f", classified {lens.band_label} whichever way the missing {tests} {resolve}"
            if lens.band_label else ", which could fall in more than one band"
        )
        parts.append(
            f"{title} for FY{lens.fiscal_year} is between {r.low} and {r.high}: "
            f"{r.unavailable} {tests} could not be evaluated{band}."
        )
    else:
        parts.append(f"{title} for FY{lens.fiscal_year} could not be fully computed (some inputs were insufficient).")

    passed = [signal_label(s.signal_key) for s in lens.signals if s.status == "pass"]
    failed = [signal_label(s.signal_key) for s in lens.signals if s.status == "fail"]
    insufficient = [signal_label(s.signal_key) for s in lens.signals if s.status == "insufficient_data"]
    if _signal_kind(lens.formula_version) == "condition":
        if passed:
            parts.append(f"Signals met: {', '.join(passed)}.")
        if failed:
            parts.append(f"Signals not met: {', '.join(failed)}.")
    elif passed or failed:
        # A component's "pass" only means it was computed. "Met" would claim a test
        # the model never runs.
        parts.append(f"Components computed: {', '.join(passed + failed)}.")
    if insufficient:
        parts.append(f"Insufficient data for: {', '.join(insufficient)}.")

    for s in lens.signals:
        for p in s.provenance:
            if p.accession_number not in citations:
                citations.append(p.accession_number)

    if lens.applicability == "computed_with_caveat":
        # Use the reason recorded on the run. Falling back to the capital-intensity
        # wording only for runs written before caveat_reason existed — asserting it
        # unconditionally would attach Altman's reasoning to Beneish's
        # out-of-calibration caveat, which is a different thing entirely.
        reason = (lens.caveat_reason or "").strip() or (
            "this is a capital-intensive company, for which the model runs structurally low"
        )
        parts.append(f"Interpret with caveat: {reason.rstrip('.')}.")

    return (" ".join(parts), citations)


def build_explanations(overview: CompanyOverviewOut) -> list[LensExplanation]:
    out: list[LensExplanation] = []
    for lens in overview.scores:
        text, citations = _lens_sentences(lens)
        out.append(
            LensExplanation(model=lens.model, fiscal_year=lens.fiscal_year, text=text, citations=citations)
        )
    return out
