# Ops 34: one figure filed at two roundings

Status: backlog (conditional: decided after Ops 33 merges)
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

- [ ] T1 Re-measure after Ops 33; decide build or close (tell Lawrence either way).
- [ ] T2 (if built) as Ops 33 T2-T6.

## Review focus

- "Half a unit" boundary: a tie counts (a filer may round either way); one unit does not.
