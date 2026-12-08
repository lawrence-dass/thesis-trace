/** Display text for a model's aggregate score.
 *
 *  The frontend no longer formats scores (Ops 11). It used to, in a TypeScript twin of
 *  `backend/explanation/score_format.py`, and the two disagreed in two places
 *  (finding `score_display_has_two_formatters`): above ~1e10, `toFixed` lost digits,
 *  and when the headline's separate `/methodology` request failed it formatted with no
 *  band edges, so OTEX FY2013's Altman 2.987 printed as "2.99", the Safe line, beside
 *  a Grey badge. The overview now carries `display_value`, formatted once on the
 *  server from the stored Decimal and the spec's own bands, and every headline prints it.
 */

/** An incomplete Piotroski year (Ops 37): the API counts it; nothing here does. */
export type SignalCoverage = {
  passed: number;
  failed: number;
  unavailable: number;
  unavailable_signals: string[];
};

export type ScoreRange = SignalCoverage & { low: number; high: number };

type ScoreLike = {
  aggregate_value: number | null;
  display_value?: string | null;
  score_range?: ScoreRange | null;
};

/** The full stored value, for a `title` tooltip beside a shortened headline. */
export function exactScore(value: number): string {
  return String(value);
}

/**
 * An exact score or a bounded range: either way something to show (Ops 37).
 *
 * The frontend twin of the API's `has_result`. Testing `aggregate_value` alone
 * shows an incomplete year as "Insufficient data" when its range is known.
 */
export function hasResult(score: ScoreLike): boolean {
  return score.aggregate_value !== null || score.score_range != null;
}

/** "5–6": the possible scores of an incomplete year, low to high. */
export function rangeText(range: ScoreRange): string {
  return `${range.low}–${range.high}`;
}

/** "1 test unavailable" / "2 tests unavailable". */
export function unavailableText(range: Pick<SignalCoverage, "unavailable">): string {
  return `${range.unavailable} ${range.unavailable === 1 ? "test" : "tests"} unavailable`;
}

/**
 * The headline text for a score, or null when there is no score.
 *
 * Falls back to the EXACT value when `display_value` is absent. That only happens
 * while a newer frontend is talking to an older API (Vercel deploys on merge; the
 * Render backend is deployed by hand). The fallback is unrounded, never re-rounded:
 * rounding here is exactly the second formatter this file used to be.
 *
 * An incomplete Piotroski year prints its range, never its lower bound (Ops 37).
 */
export function scoreText(score: ScoreLike): string | null {
  if (score.aggregate_value === null) return score.score_range ? rangeText(score.score_range) : null;
  return score.display_value ?? exactScore(score.aggregate_value);
}
