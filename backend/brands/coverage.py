"""Why a filer shows no acquired brands, declared as data (Story 13.7b, D-ab).

Consulted only when a filer has no brand figures; rows always win. Never inferred
from absence: a filer nobody reviewed (KO, NKE) gets `not_reviewed`, which says
nothing about whether it owns brands. The `segments/kinds.py` pattern, without a
table: a reason is read where it is shown, and changes no figure.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

import yaml

from canonicalization.mappings import BRAND_MEMBERS, SEGMENT_BRAND_MEMBERS

REASON_CODES = frozenset({"no_brand_intangibles", "out_of_scope_ifrs", "not_reviewed"})
SPEC_PATH = Path(__file__).parent / "specs" / "brand_coverage_v1.yaml"
_TOP_KEYS = frozenset({"coverage_version", "filers", "undeclared"})
_ENTRY_KEYS = frozenset({"reason_code", "note", "source"})


@dataclass(frozen=True)
class BrandAbsence:
    reason_code: str
    note: str


@dataclass(frozen=True)
class BrandCoverageSpec:
    coverage_version: str
    filers: dict[str, BrandAbsence]
    undeclared: BrandAbsence

    def absence_for(self, issuer_cik: str) -> BrandAbsence:
        return self.filers.get(issuer_cik, self.undeclared)


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader keeps the last of two duplicate keys; this one refuses them."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise ValueError(f"brand coverage: {key!r} is declared twice")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _entry(name: str, body: dict) -> BrandAbsence:
    if set(body) != _ENTRY_KEYS:
        raise ValueError(f"brand coverage: {name} must declare exactly {sorted(_ENTRY_KEYS)}")
    if body["reason_code"] not in REASON_CODES:
        raise ValueError(f"brand coverage: {name} has unknown reason_code {body['reason_code']!r}")
    for key in ("note", "source"):
        if not isinstance(body[key], str) or not body[key].strip():
            raise ValueError(f"brand coverage: {name} has no {key}")
    return BrandAbsence(reason_code=body["reason_code"], note=body["note"])


def _brand_filers() -> frozenset[str]:
    return frozenset(m.issuer_cik for m in BRAND_MEMBERS) | frozenset(
        m.issuer_cik for m in SEGMENT_BRAND_MEMBERS
    )


def parse_brand_coverage(text: str, brand_filers: Collection[str] | None = None) -> BrandCoverageSpec:
    data = yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 — a SafeLoader subclass
    if set(data) != _TOP_KEYS:
        raise ValueError(f"brand coverage: top-level keys must be exactly {sorted(_TOP_KEYS)}")
    filers = {}
    for cik, body in data["filers"].items():
        # An unquoted CIK loads as an integer and would never match an issuer.
        if not isinstance(cik, str) or len(cik) != 10 or not cik.isdigit():
            raise ValueError(f"brand coverage: {cik!r} is not a quoted 10-digit CIK")
        filers[cik] = _entry(cik, body)
        if filers[cik].reason_code == "not_reviewed":
            raise ValueError(f"brand coverage: {cik} declares not_reviewed, which is the default")
    undeclared = _entry("undeclared", data["undeclared"])
    if undeclared.reason_code != "not_reviewed":
        # The default may only admit ignorance; it can never claim a filer has no brands.
        raise ValueError("brand coverage: undeclared must be not_reviewed")
    # Against what the mapping spec EXECUTES: these filers resolve brand members.
    mapped = _brand_filers() if brand_filers is None else frozenset(brand_filers)
    for cik in sorted(mapped & set(filers)):
        raise ValueError(f"brand coverage: issuer {cik} has brand members but is declared absent")
    return BrandCoverageSpec(
        coverage_version=data["coverage_version"], filers=filers, undeclared=undeclared
    )


BRAND_COVERAGE = parse_brand_coverage(SPEC_PATH.read_text())
if BRAND_COVERAGE.coverage_version != SPEC_PATH.stem:
    raise ValueError(f"{SPEC_PATH.name} declares coverage_version {BRAND_COVERAGE.coverage_version!r}")
