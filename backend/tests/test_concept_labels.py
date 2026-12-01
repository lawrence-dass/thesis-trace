"""Ops 14: every concept a score can cite has a readable name on the page.

A breakdown row's source chip can only cite one of the scored formulas' `inputs`, so the
frontend's `conceptLabels.json` must hold exactly that set: a missing label would show a
raw key, an extra one would mean a spec dropped an input and the map kept it.
"""

from __future__ import annotations

import json
from pathlib import Path

from formulas.engine import load_spec

MODEL_SPECS = ("piotroski_v1", "altman_v1", "beneish_v1", "sloan_v1")
LABELS = Path(__file__).resolve().parents[2] / "frontend" / "app" / "lib" / "conceptLabels.json"


def test_concept_labels_cover_exactly_the_scored_inputs() -> None:
    inputs = {concept for spec in MODEL_SPECS for concept in load_spec(spec).raw["inputs"]}
    assert len(inputs) == 17  # positive control: the specs were actually read
    labels = json.loads(LABELS.read_text())
    assert inputs - labels.keys() == set(), "a scored input has no readable name"
    assert labels.keys() - inputs == set(), "a label for a concept no score reads"
    assert all(isinstance(v, str) and v.strip() for v in labels.values())
