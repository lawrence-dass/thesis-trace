## Deferred from: code review of ops-33-restated-years-follow-a-published-rule (2026-12-07)

- `scripts/ambiguity_candidates.py:68`: the read-only diagnostic claims to apply the
  canonicalizer's filters but omits issuer/accession exclusions and amendment
  replacement. Its loop admits the excluded OTEX FY2009 weighted-average share fact
  (accession `0001193125-09-179839`). Both independent reviewers identified this;
  the production selector applies the exclusions at `canonicalize.py:460`. Should-fix,
  deferred under the frozen scope because it neither stores nor renders a figure and
  is outside OPS-33's acceptance criteria.
