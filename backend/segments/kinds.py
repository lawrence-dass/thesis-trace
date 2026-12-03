"""What each filer's "segment" means, stored as data (Story 13.5c).

One row per issuer per kind_version: a kind, or a reason there is none (AD-16).
An issuer the spec does not list gets the spec's `undeclared` answer, never a
guessed kind and never a missing row.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

import yaml
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IssuerSegmentKind
from canonicalization.mappings import SEGMENT_AXES

OK = "ok"
INSUFFICIENT = "insufficient_data"
KINDS = frozenset({"product_category", "geography", "brand"})
REASON_CODES = frozenset(
    {"no_segment_axis", "single_generic_member", "out_of_scope_ifrs", "not_reviewed"}
)
SPEC_PATH = Path(__file__).parent / "specs" / "segment_kinds_v1.yaml"
_TOP_KEYS = frozenset({"kind_version", "note", "filers", "undeclared"})
_ENTRY_KEYS = frozenset({"kind", "reason_code", "note"})
_KEY_COLUMNS = frozenset({"issuer_cik", "kind_version"})


@dataclass(frozen=True)
class SegmentKind:
    kind: str | None
    reason_code: str | None
    note: str

    @property
    def status(self) -> str:
        return OK if self.kind else INSUFFICIENT


@dataclass(frozen=True)
class SegmentKindSpec:
    kind_version: str
    note: str
    filers: dict[str, SegmentKind]
    undeclared: SegmentKind

    def for_issuer(self, issuer_cik: str) -> SegmentKind:
        return self.filers.get(issuer_cik, self.undeclared)


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader keeps the last of two duplicate keys; this one refuses them."""

    def construct_mapping(self, node, deep=False):
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise ValueError(f"segment kinds: {key!r} is declared twice")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def _entry(name: str, body: dict) -> SegmentKind:
    unread = sorted(set(body) - _ENTRY_KEYS)
    if unread:
        raise ValueError(f"segment kinds: {name} declares {unread}, which no code reads")
    kind, reason_code, note = body.get("kind"), body.get("reason_code"), body.get("note")
    if (kind is None) == (reason_code is None):
        raise ValueError(f"segment kinds: {name} needs exactly one of kind and reason_code")
    if kind is not None and kind not in KINDS:
        raise ValueError(f"segment kinds: {name} has unknown kind {kind!r}")
    if reason_code is not None and reason_code not in REASON_CODES:
        raise ValueError(f"segment kinds: {name} has unknown reason_code {reason_code!r}")
    if not isinstance(note, str) or not note.strip():
        raise ValueError(f"segment kinds: {name} has no note")
    return SegmentKind(kind=kind, reason_code=reason_code, note=note)


def parse_segment_kinds(
    text: str, segment_axes: Collection[tuple[str, str]] = SEGMENT_AXES
) -> SegmentKindSpec:
    data = yaml.load(text, Loader=_UniqueKeyLoader)  # noqa: S506 — a SafeLoader subclass
    if set(data) != _TOP_KEYS:
        raise ValueError(f"segment kinds: top-level keys must be exactly {sorted(_TOP_KEYS)}")
    filers = {}
    for cik, body in data["filers"].items():
        # An unquoted CIK loads as an integer and would never match an issuer.
        if not isinstance(cik, str) or len(cik) != 10 or not cik.isdigit():
            raise ValueError(f"segment kinds: {cik!r} is not a quoted 10-digit CIK")
        filers[cik] = _entry(cik, body)
    undeclared = _entry("undeclared", data["undeclared"])
    if undeclared.kind is not None:
        raise ValueError("segment kinds: undeclared may not default a kind (AD-16)")
    # Against what the pipeline EXECUTES: these filers produce segment payloads.
    for cik in sorted({cik for cik, _ in segment_axes}):
        if cik not in filers or filers[cik].kind is None:
            raise ValueError(f"segment kinds: issuer {cik} has segment payloads but no kind")
    return SegmentKindSpec(
        kind_version=data["kind_version"], note=data["note"], filers=filers, undeclared=undeclared
    )


SEGMENT_KINDS = parse_segment_kinds(SPEC_PATH.read_text())
if SEGMENT_KINDS.kind_version != SPEC_PATH.stem:
    raise ValueError(f"{SPEC_PATH.name} declares kind_version {SEGMENT_KINDS.kind_version!r}")


async def materialize_segment_kind(session: AsyncSession, issuer_cik: str) -> str:
    """Write this issuer's one kind row; return its kind, or the reason there is none."""
    entry = SEGMENT_KINDS.for_issuer(issuer_cik)
    values = {
        "issuer_cik": issuer_cik,
        "kind_version": SEGMENT_KINDS.kind_version,
        "status": entry.status,
        "kind": entry.kind,
        "reason_code": entry.reason_code,
        "note": entry.note,
        "computed_at": func.now(),
    }
    statement = pg_insert(IssuerSegmentKind).values(**values)
    await session.execute(
        statement.on_conflict_do_update(
            constraint="uq_issuer_segment_kinds_key",
            set_={c: statement.excluded[c] for c in values if c not in _KEY_COLUMNS},
        )
    )
    return entry.kind or entry.reason_code
