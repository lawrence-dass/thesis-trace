"""Ops 12 sweep: no component model's explanation says a signal was "met".

Reads every company's explanations from a running API (default the local one) and
counts each model's sentences by wording. Exits 1 if an Altman or Beneish sentence
says "Signals met" or "Signals not met". This checks what the API serves; the
wording itself is pinned by tests/test_explanation_signal_kind.py.

    make py F=scripts/check_explanation_wording.py ARGS="http://localhost:8001/api"
"""

from __future__ import annotations

import json
import sys
import urllib.request
from collections import Counter

COMPONENT_MODELS = {"altman", "beneish"}


def get(api: str, path: str):
    with urllib.request.urlopen(api + path, timeout=60) as r:
        return json.load(r)


def main(api: str) -> int:
    companies = get(api, "/companies")
    rows = companies if isinstance(companies, list) else companies.get("companies", [])
    tickers = [c["ticker"] for c in rows]
    counts: Counter = Counter()
    examples: dict = {}
    for t in tickers:
        for lens in get(api, f"/companies/{t}/explanation")["explanations"]:
            text = lens["text"]
            tags = [
                tag
                for tag, phrase in (
                    ("met", "Signals met"),
                    ("not-met", "Signals not met"),
                    ("components", "Components computed"),
                    ("insufficient", "Insufficient data for"),
                )
                if phrase in text
            ]
            key = (lens["model"], "+".join(tags) or "none")
            counts[key] += 1
            examples.setdefault(key, (t, lens["fiscal_year"], text))

    print(f"{len(tickers)} companies, {sum(counts.values())} explanations")
    for (model, tags), n in sorted(counts.items()):
        t, fy, text = examples[(model, tags)]
        print(f"{n:5d}  {model:10s} {tags:28s} e.g. {t} FY{fy}: {text}")

    # Positive control: a sweep that read nothing must not report clean.
    if not any(model in COMPONENT_MODELS for model, _ in counts):
        print("no Altman or Beneish explanation was read; the sweep proves nothing")
        return 1
    bad = sum(n for (model, tags), n in counts.items() if model in COMPONENT_MODELS and "met" in tags)
    print(f"\ncomponent sentences claiming 'met': {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001/api"))
