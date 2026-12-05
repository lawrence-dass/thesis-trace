"""Story 13.8a: each browser-check subject reaches the path it was chosen for.

Story 6.6 was clean on the four filers it rendered and broken on the two it did not,
because its subjects were picked by convenience. This script turns "chosen by code
path" from a claim into a check: it reads each subject's Acquired Brands payload from
a running API and asserts the path literally. Fields are read by key, so a renamed
field raises rather than reading as empty; every check prints a named PASS or FAIL
line; and a run that reads no subject fails.

    make py F=scripts/verify_render_subjects.py ARGS="http://localhost:8001/api"
"""

from __future__ import annotations

import json
import sys
import urllib.request
from collections.abc import Callable


def get(api: str, path: str):
    with urllib.request.urlopen(api + path, timeout=60) as r:
        return json.load(r)


def absent(reason: str) -> Callable[[dict], list[str]]:
    def check(ab: dict) -> list[str]:
        problems = []
        if ab["status"] != "insufficient_data":
            problems.append(f"status {ab['status']!r}, expected 'insufficient_data'")
        if ab["reason_code"] != reason:
            problems.append(f"reason_code {ab['reason_code']!r}, expected {reason!r}")
        if ab["brands"]:
            problems.append(f"{len(ab['brands'])} brand rows on an absence path")
        return problems

    return check


def named_brands(ab: dict) -> list[dict]:
    return [b for b in ab["brands"] if b["kind"] == "named_brand"]


def cpb(ab: dict) -> list[str]:
    problems = []
    if ab["status"] != "ok":
        problems.append(f"status {ab['status']!r}, expected 'ok'")
    # Positive control: the richest subject must actually carry brand rows.
    if not named_brands(ab):
        problems.append("no named_brand rows")
    if not any(b["impairment_level"] == "brand" for b in ab["brands"]):
        problems.append("no brand-level impairment series")
    if ab["disclosure"] is None:
        problems.append("no 10%-or-less disclosure")
    labels = {b["label"] for b in ab["brands"]}
    if "Rao's" not in labels:
        problems.append(f"Rao's missing from {sorted(labels)}")
    return problems


def qsr(ab: dict) -> list[str]:
    problems = []
    if ab["status"] != "ok":
        problems.append(f"status {ab['status']!r}, expected 'ok'")
    if ab["segment_kind"] != "brand":
        problems.append(f"segment_kind {ab['segment_kind']!r}, expected 'brand'")
    levels = {b["impairment_level"] for b in ab["brands"]}
    if levels != {"filer_only"}:
        problems.append(f"impairment levels {sorted(map(str, levels))}, expected ['filer_only']")
    if len(named_brands(ab)) != 4:
        problems.append(f"{len(named_brands(ab))} named brands, expected 4")
    return problems


def zts(ab: dict) -> list[str]:
    problems = []
    if ab["status"] != "ok":
        problems.append(f"status {ab['status']!r}, expected 'ok'")
    kinds = [b["kind"] for b in ab["brands"]]
    if kinds != ["aggregate"]:
        problems.append(f"brand kinds {kinds}, expected ['aggregate']")
    if ab["segment_kind"] != "geography":
        problems.append(f"segment_kind {ab['segment_kind']!r}, expected 'geography'")
    return problems


SUBJECTS: dict[str, Callable[[dict], list[str]]] = {
    "CPB": cpb,
    "QSR": qsr,
    "ZTS": zts,
    "OTEX": absent("no_brand_intangibles"),
    "SHOP": absent("no_brand_intangibles"),
    "CP": absent("no_brand_intangibles"),
    "BCE": absent("out_of_scope_ifrs"),
    "KO": absent("not_reviewed"),
}


def main(api: str) -> int:
    try:
        companies = get(api, "/companies")
        rows = companies if isinstance(companies, list) else companies["companies"]
        universe = {c["ticker"] for c in rows}
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"FAIL subjects /companies: {type(error).__name__}: {error}")
        return 1
    failed = 0
    read = 0
    for ticker, check in SUBJECTS.items():
        if ticker not in universe:
            print(f"FAIL {ticker:5s} not in /companies")
            failed += 1
            continue
        try:
            ab = get(api, f"/companies/{ticker}/overview")["acquired_brands"]
            problems = check(ab)
            detail = ab["reason_code"] or f"{len(ab['brands'])} series, FY{ab['latest_fiscal_year']}"
            read += 1
        except (OSError, KeyError, TypeError, ValueError) as error:
            print(f"FAIL {ticker:5s} overview: {type(error).__name__}: {error}")
            failed += 1
            continue
        if problems:
            failed += 1
            print(f"FAIL {ticker:5s} " + "; ".join(problems))
        else:
            print(f"PASS {ticker:5s} {ab['status']} ({detail})")

    if read == 0:
        print("FAIL subjects: no subject was read; the check proves nothing")
        return 1
    print(f"\n{read}/{len(SUBJECTS)} subjects read, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/api"))
