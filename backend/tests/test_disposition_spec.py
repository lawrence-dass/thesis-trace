"""Disposition declarations must carry usable explanations."""
import pytest
from tests.test_disposition_data_quality import mod, _entry, _spec


def test_a_disposition_requires_nonempty_cause_and_evidence(tmp_path) -> None:
    spec = {"OTEX": [_entry("shares_outstanding", 2008, ["50780", "50780000"], "resolved",
                           resolves_to="50780000", cause="   ", evidence="   ")]}
    with pytest.raises(mod.Refusal, match="cause.*evidence"):
        mod.load_entries(_spec(tmp_path, spec))
