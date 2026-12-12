"""Ops 38 (#242): does BCE file a year-end share count anywhere in its company facts?

One read-only request to data.sec.gov for BCE Inc. (CIK 0000718940), approved by
Lawrence on 2026-12-11. Lists every share-count concept with the period ends it covers,
so the story can tell a missing year-end count from an untried tag.
Run: make py F=scripts/ops38_bce_share_tags.py
"""

import asyncio
from collections import defaultdict

from ingestion.edgar import fetch_company_facts

CIK = "0000718940"


async def main() -> None:
    facts = await fetch_company_facts(CIK)
    found: dict[tuple[str, str], dict[str, set]] = defaultdict(lambda: defaultdict(set))
    for taxonomy, concepts in facts.get("facts", {}).items():
        for concept, body in concepts.items():
            lowered = concept.lower()
            if "share" not in lowered or "price" in lowered or "based" in lowered:
                continue
            if not any(word in lowered for word in ("outstanding", "issued", "number", "treasury")):
                continue
            for unit, rows in body.get("units", {}).items():
                for row in rows:
                    found[(taxonomy, concept)][row["end"]].add(
                        (row.get("form"), row.get("fy"), row["val"], unit)
                    )
    for (taxonomy, concept), by_end in sorted(found.items()):
        year_ends = sorted(end for end in by_end if end.endswith("-12-31"))
        others = len(by_end) - len(year_ends)
        print(f"\n{taxonomy}:{concept}  Dec-31 ends: {len(year_ends)}, other ends: {others}")
        for end in year_ends:
            values = sorted({(form, val) for form, _fy, val, _unit in by_end[end]})
            print(f"    {end}  {values}")


asyncio.run(main())
