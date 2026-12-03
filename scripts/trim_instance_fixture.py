"""Fetch one filing's Inline XBRL instance and trim it to a test fixture (Story 13.6b).

    make py F=scripts/trim_instance_fixture.py ARGS="<cik> <accession> <output.xml>"

LIVE SEC REQUESTS (www.sec.gov, two per filing). Name the ticker, CIK and accession and
get a yes first (CLAUDE.md, standing preference 4).

The trim rule is the one test_inline_xbrl.py documents: keep every numeric fact on the
four acquisition axes, plus the first 12 undimensioned contexts that carry numeric facts.
Nothing on those four axes is dropped, so the fixture can show that a member is absent.
Prints what the FULL document held, which the trimmed file cannot prove by itself.
"""

from __future__ import annotations

import asyncio
import io
import sys
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree

XBRLI = "{http://www.xbrl.org/2003/instance}"
LINK = "{http://www.xbrl.org/2003/linkbase}"
AXES = (
    "us-gaap:BusinessAcquisitionAxis",
    "us-gaap:StatementBusinessSegmentsAxis",
    "us-gaap:IndefiniteLivedIntangibleAssetsByMajorClassAxis",
    "us-gaap:FiniteLivedIntangibleAssetsByMajorClassAxis",
)
UNDIMENSIONED_CAP = 12


def trim(document: str) -> tuple[str, dict]:
    for _, (prefix, uri) in ElementTree.iterparse(io.StringIO(document), events=("start-ns",)):
        if prefix and uri != XBRLI.strip("{}"):
            ElementTree.register_namespace(prefix, uri)
    root = ElementTree.fromstring(document)
    contexts = {c.get("id"): c for c in root.findall(f"{XBRLI}context")}
    facts = [e for e in root if e.get("unitRef") and (e.text or "").strip()]
    with_facts = {f.get("contextRef") for f in facts}

    members: dict[str, set[str]] = defaultdict(set)
    keep: set[str] = set()
    undimensioned = 0
    for context_id, context in contexts.items():
        dimensions = [e for e in context.iter() if e.get("dimension")]
        for element in dimensions:
            if element.get("dimension") in AXES:
                members[element.get("dimension")].add((element.text or "").strip())
        if context_id not in with_facts:
            continue
        if any(e.get("dimension") in AXES for e in dimensions):
            keep.add(context_id)
        elif (
            not dimensions
            and context.find(f"{XBRLI}entity/{XBRLI}segment") is None
            and context.find(f"{XBRLI}scenario") is None
            and undimensioned < UNDIMENSIONED_CAP
        ):
            keep.add(context_id)
            undimensioned += 1

    kept_facts = [f for f in facts if f.get("contextRef") in keep]
    units = {f.get("unitRef") for f in kept_facts}
    wanted = {id(f) for f in kept_facts}
    for element in list(root):
        kept = (
            id(element) in wanted
            or element.tag == f"{LINK}schemaRef"
            or (element.tag == f"{XBRLI}context" and element.get("id") in keep)
            or (element.tag == f"{XBRLI}unit" and element.get("id") in units)
        )
        if not kept:
            root.remove(element)
    ElementTree.indent(root, space="    ")
    summary = {
        "full contexts": len(contexts),
        "full numeric facts": len(facts),
        "kept contexts": len(keep),
        "kept facts": len(kept_facts),
        **{f"members on {axis}": sorted(members[axis]) for axis in AXES},
    }
    return ElementTree.tostring(root, encoding="unicode") + "\n", summary


async def main(cik: str, accession: str, output: str) -> None:
    from ingestion.edgar import fetch_instance_document

    document = await fetch_instance_document(cik, accession)
    trimmed, summary = trim(document)
    Path(output).write_text(trimmed)
    print(f"{accession}: {len(document):,} characters fetched, {len(trimmed):,} written")
    for key, value in summary.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    asyncio.run(main(*sys.argv[1:]))
