"""Pure API presentation of stored model years. No query, score or classification.

Display strings and stored bands are copied from the overview's score objects,
which have already passed through its sole Decimal formatter. A shared background
is safe only when every run's own published band definition agrees.
"""

from collections.abc import Callable, Sequence

from api.schemas import HistoryBandOut, LensScoreOut, ModelHistoryOut, ModelHistoryYearOut
from explanation.signal_labels import SIGNAL_LABEL


def _missing_reason(score: LensScoreOut) -> str:
    if score.applicability == "excluded_out_of_scope":
        return "Excluded from this model's scope."
    missing = [
        SIGNAL_LABEL.get(signal.signal_key, signal.signal_key)
        for signal in score.signals if signal.status == "insufficient_data"
    ]
    return "Insufficient data" + (": missing " + ", ".join(missing) if missing else "") + "."


def histories_for_scores(
    scores: Sequence[LensScoreOut], spec_raw: Callable[[str], dict | None]
) -> list[ModelHistoryOut]:
    """Project already-loaded scores into one history per model.

    The calendar span is the report's available stored years, so an absent model
    run at either end or between years remains visible rather than disappearing.
    """
    if not scores:
        return []
    first = min(s.fiscal_year for s in scores)
    last = max(s.fiscal_year for s in scores)
    grouped: dict[str, dict[int, LensScoreOut]] = {}
    for score in scores:
        grouped.setdefault(score.model, {})[score.fiscal_year] = score

    histories = []
    for model, by_year in grouped.items():
        years = []
        for year in range(last, first - 1, -1):
            score = by_year.get(year)
            years.append(ModelHistoryYearOut(
                fiscal_year=year,
                aggregate_value=score.aggregate_value if score else None,
                display_value=score.display_value if score else None,
                score_range=score.score_range if score else None,
                signal_coverage=score.signal_coverage if score else None,
                band_label=score.band_label if score else None,
                formula_version=score.formula_version if score else None,
                applicability=score.applicability if score else None,
                missing_reason=(
                    None if score and score.has_result else
                    _missing_reason(score) if score else "No stored run for this fiscal year."
                ),
            ))
        # An incomplete Piotroski year with a range is a result, not a gap (Ops 37).
        scored = [y for y in years if y.has_result]
        definitions = []
        for version in dict.fromkeys(s.formula_version for s in by_year.values()):
            raw = spec_raw(version)
            definitions.append((raw or {}).get("bands"))
        shared = definitions[0]
        reason = None
        if not all(d and d.get("classes") for d in definitions):
            reason = "Shared band shading is unavailable because a historical formula's published bands are unavailable."
        elif any(d["classes"] != shared["classes"] for d in definitions):
            reason = "Shared band shading is omitted because historical formula versions use different band definitions."

        if not scored:
            latest_run = by_year[max(by_year)]
            reading = f"No scored year is available. FY{latest_run.fiscal_year}: " + _missing_reason(latest_run)
            if latest_run.fiscal_year < last:
                reading += f" No stored run for the most recent year, FY{last}."
        elif scored[0].fiscal_year < last:
            reading = f"No score since FY{scored[0].fiscal_year}; the most recent year, FY{last}, has no score."
        else:
            latest = scored[0]
            streak = 0
            if reason is None and latest.band_label is not None:
                # A year continues the streak only with the same KNOWN band: an
                # incomplete year whose unknowns could change its band has none, so
                # it ends the streak rather than being assumed to share it (Ops 37).
                for year in years:
                    if not year.has_result or year.band_label != latest.band_label:
                        break
                    streak += 1
            reading = (
                f"{latest.band_label} for {streak} consecutive years through FY{last}."
                if streak > 1 else f"Latest available score is from FY{latest.fiscal_year}."
            )
        histories.append(ModelHistoryOut(
            model=model,
            category=next(iter(by_year.values())).category,
            latest_observed_fiscal_year=last,
            latest_scored_fiscal_year=scored[0].fiscal_year if scored else None,
            scored_count=len(scored),
            total_count=len(years),
            reading=reading,
            years=years,
            bands=[HistoryBandOut(**b) for b in shared["classes"]] if reason is None else [],
            bands_citation=shared.get("citation") if reason is None else None,
            bands_unavailable_reason=reason,
        ))
    return histories
