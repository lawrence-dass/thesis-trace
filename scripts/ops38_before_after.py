"""Ops 38 (#242) AC 6: every filer-year the year-end share count changes, before vs after.

    make py F=scripts/ops38_before_after.py ARGS="save /path/before.json"
    make py F=scripts/ops38_before_after.py ARGS="diff /path/before.json"

`save` records, per issuer, the current state of everything the share count reaches:

- shares_outstanding (canonical, the issuer's numerically newest mapping version);
- every live Altman run: Z, band, applicability, caveat, and each component's input;
- every live Piotroski run: aggregate, applicability, and the shares_not_diluted signal;
- each reverse DCF row (one per spec version): year, implied growth, market cap,
  insufficient flag and reason.

`diff` re-reads the store and prints each key that differs, including keys present on
one side only, so a figure that appears or disappears is listed, not only one that moves
(Ops 42: a mapping change can make NEW years computable). It also reports the mapping
version of each issuer's shares_outstanding and the formula versions of live runs, so a
pass that silently left an issuer behind shows up (Ops 42 learning).

Values are the stored NUMERIC's exact text, never floats. Read-only.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

import asyncpg

SHARES = """
select i.ticker, cf.fiscal_year, cf.value::text as value, cf.mapping_version
from canonical_facts cf join issuers i on i.cik = cf.issuer_cik
where cf.canonical_concept = 'shares_outstanding' and not cf.superseded
  -- Numeric order: max() on the text puts 'concepts_v9' above 'concepts_v22'.
  and cf.mapping_version = (select c2.mapping_version from canonical_facts c2
                            where c2.issuer_cik = cf.issuer_cik and not c2.superseded
                            order by (regexp_replace(c2.mapping_version, '\\D', '', 'g'))::int desc
                            limit 1)
"""

RUNS = """
select i.ticker, sr.model, sr.fiscal_year, sr.formula_version,
       sr.aggregate_value::text as aggregate_value, sr.applicability, sr.caveat_reason,
       r.signal_key, r.status, r.value::text as value, r.input_value::text as input_value,
       r.band_label
from score_runs sr join issuers i on i.cik = sr.issuer_cik
left join score_results r on r.score_run_id = sr.id
where not sr.superseded and sr.model in ('altman', 'piotroski')
"""

DCF = """
select i.ticker, d.spec_version, d.fiscal_year, d.implied_growth::text as implied_growth,
       d.market_cap::text as market_cap, d.insufficient_data, d.reason
from reverse_dcf_runs d join issuers i on i.cik = d.issuer_cik
"""


async def read_store() -> tuple[dict[str, object], dict[str, set[str]]]:
    url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(url)
    try:
        shares = await conn.fetch(SHARES)
        runs = await conn.fetch(RUNS)
        dcf = await conn.fetch(DCF)
    finally:
        await conn.close()

    state: dict[str, object] = {}
    versions: dict[str, set[str]] = {}
    for r in shares:
        state[f"{r['ticker']}|FY{r['fiscal_year']}|shares"] = r["value"]
        versions.setdefault(r["ticker"], set()).add(f"mapping {r['mapping_version']}")
    for r in runs:
        model = str(r["model"]).lower()
        base = f"{r['ticker']}|FY{r['fiscal_year']}|{model}"
        versions.setdefault(r["ticker"], set()).add(f"{model} {r['formula_version']}")
        state[f"{base}|aggregate"] = [r["aggregate_value"], str(r["applicability"]), r["caveat_reason"]]
        key = r["signal_key"]
        if key is None:
            continue
        if model == "altman":
            state[f"{base}|{key}"] = [str(r["status"]), r["input_value"], r["value"], r["band_label"]]
        elif key == "shares_not_diluted":
            state[f"{base}|{key}"] = str(r["status"])
    for r in dcf:
        # One row per (issuer, spec_version): keying on the ticker alone let the v1 row
        # overwrite the v2 one, and the diff reported no reverse-DCF change at all.
        state[f"{r['ticker']}|reverse_dcf|{r['spec_version']}"] = [
            r["fiscal_year"], r["implied_growth"], r["market_cap"], r["insufficient_data"], r["reason"]
        ]
    return state, versions


def main(mode: str, path: str) -> int:
    current, versions = asyncio.run(read_store())
    if not current:
        print("FAIL: the store holds nothing to snapshot")
        return 1
    if mode == "save":
        with open(path, "w") as f:
            json.dump(current, f, indent=1, sort_keys=True)
        print(f"saved {len(current)} keys to {path}")
        return 0
    with open(path) as f:
        before = json.load(f)
    if not before:
        print("FAIL: the snapshot is empty")
        return 1
    changed = [k for k in sorted(before.keys() | current.keys()) if before.get(k) != current.get(k)]
    print(f"compared {len(before)} before / {len(current)} after; {len(changed)} keys differ\n")
    for k in changed:
        print(f"{k}\n    before {before.get(k, 'ABSENT')}\n    after  {current.get(k, 'ABSENT')}")
    print("\nversions in use per issuer:")
    for t in sorted(versions):
        print(f"  {t:<6} {', '.join(sorted(versions[t]))}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("save", "diff"):
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
