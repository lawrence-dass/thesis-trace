# Ops 34: one figure filed at two roundings

Status: closed: not needed (Ops 33 resolved every rounding pair)
Date: 2026-12-07
Issue: #232 (M3). Third of three data-quality stories.

## Intent

AD-3 rule 3 says "higher decimals precision" wins, but it has never had data:
`raw_facts.decimals` is never written, and SEC's company-facts JSON does not carry
`decimals` (`engineering-findings.yaml#ad3_decimals_tiebreak_has_never_had_data`). It also
sits AFTER the tie test, so it can only reorder, never resolve a warning. Where the
competing values are one figure at two roundings (`is_precision_pair`, already used by
the dispositions: the finer value lies within half a unit of the coarser), select the
finer one.

## Condition (measured 2026-12-07)

The 49 rounding-pair warnings were NVDA 11 and SHOP 18 (resolved by Ops 32 through the
original filing) and NKE 11 and CP 9 (resolved by Ops 33 through the earliest report, which
is the finer value). **If no rounding pair is left after Ops 33, this story closes as not
needed**: record the measurement here, close its issue, and keep the finding open. If any
is left, build it with the ACs below.

## Acceptance criteria (only if built)

1. `is_precision_pair` moves from `scripts/` into the backend, and the dispositions
   script imports it from there.
2. Within a tied tier, a precision pair resolves to the finer value; three values, a
   same-precision pair, or a pair further apart than half a unit stays flagged.
3. AD-3 rule 3's spine text and the docstring describe what actually runs.
4. Same diff and verification bar as Ops 32 AC 4-5; literal tests; mutations; dispositions;
   browser; production step by step.

## Tasks

- [x] T1 Re-measure after Ops 33; decide build or close (tell Lawrence either way).
- [ ] T2 (if built) as Ops 33 T2-T6.

## Closure verification — 2026-12-08

Dev: 43 open ambiguous selections became 0 after Ops 33, including the remaining
20 rounding pairs (NKE 11, CP 9). Ops 32 had already closed NVDA 11 and SHOP 18.
Production (13 filers, no NKE): 32 open ambiguous selections became 0, including
all 9 CP rounding pairs. Re-selection filled 33 figures (32 direct, 1 derived),
superseded 0 canonical facts, and the subsequent 794 score runs reproduce all 11
target production scores. The API and browser checks show no ambiguity warning for
AAPL, CP, KO, BCE or MSFT; the disposition dry run matches 1 OTEX row, changes 0.

No rounding pair remains, so T2 does not apply. Issue #232 is closed as not needed;
the [measurement comment](https://github.com/lawrence-dass/thesis-trace/issues/232#issuecomment-7518579209)
records both environments. The underlying `ad3_decimals_tiebreak_has_never_had_data`
finding remains open; no precision-selection code was added.

## Review focus

- "Half a unit" boundary: a tie counts (a filer may round either way); one unit does not.
