"""Ops 47 (#255): scripts/prod_warm.py passes a page only when every read it rendered is current.

No network: `warm` takes its fetch, sleep and output as arguments. Expected values are literals.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import yaml

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "prod_warm.py"
_spec = importlib.util.spec_from_file_location("prod_warm", _PATH)
prod_warm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(prod_warm)

API = "https://api.test"
WEB = "https://web.test"
READS = ("overview", "citations", "explanation", "changes")


def stamp_html(reads: dict[str, str]) -> str:
    value = ";".join(f"{path}={d}" for path, d in sorted(reads.items()))
    return f'<html><body><main><div hidden="" id="tt-reads" data-reads="{value}"></div></main></body></html>'


def test_the_digest_matches_the_frontends() -> None:
    # The same literal is pinned in frontend/app/components/ReadStamp.test.ts: the two
    # languages must hash a non-ASCII body identically or no page would ever agree.
    assert prod_warm.digest('{"name":"Nestlé","value":1.5}'.encode()) == "501392197fe5addf"


def test_the_stamp_is_read_from_the_page() -> None:
    html = stamp_html({"/api/companies/KO/overview": "aaaa", "/api/methodology/altman": "bbbb"})
    assert prod_warm.parse_stamp(html) == {"/api/companies/KO/overview": "aaaa", "/api/methodology/altman": "bbbb"}
    assert prod_warm.parse_stamp("<html><body>no stamp</body></html>") is None


def _current(table: dict[str, str]):
    return lambda path: table[path]


def test_a_current_page_agrees() -> None:
    reads = {f"/api/companies/KO/{r}": f"{i}" * 16 for i, r in enumerate(READS)}
    assert prod_warm.disagreements("KO", reads, _current(reads)) == []


def test_any_stale_read_disagrees_and_is_named() -> None:
    api = {f"/api/companies/KO/{r}": f"{i}" * 16 for i, r in enumerate(READS)}
    for read in READS:
        page = {**api, f"/api/companies/KO/{read}": "ffffffffffffffff"}
        assert prod_warm.disagreements("KO", page, _current(api)) == [
            f"{read}: page ffffffffffffffff, API {api[f'/api/companies/KO/{read}']}"
        ]


def test_a_page_missing_a_read_or_its_stamp_disagrees() -> None:
    api = {f"/api/companies/KO/{r}": "0" * 16 for r in READS}
    page = {k: v for k, v in api.items() if not k.endswith("/citations")}
    assert prod_warm.disagreements("KO", page, _current(api)) == ["citations: not rendered"]
    assert prod_warm.disagreements("KO", None, _current(api)) == ["no read stamp on the page"]


class FakeSite:
    """An API and a frontend whose page turns current after `stale_loads` visits."""

    def __init__(self, stale_loads: dict[str, int], refresh_status: int = 200) -> None:
        self.bodies = {f"/api/companies/{t}/{r}": f'{{"t":"{t}","r":"{r}"}}'.encode()
                       for t in stale_loads for r in READS}
        self.stale_loads = dict(stale_loads)
        self.refresh_status = refresh_status
        self.calls: list[tuple[str, str]] = []

    def __call__(self, url: str, *, method: str = "GET", headers=None, timeout: float = 120):
        self.calls.append((method, url))
        if url == f"{API}/api/companies":
            return 200, json.dumps([{"ticker": t} for t in self.stale_loads]).encode()
        if url.startswith(f"{API}/"):
            return 200, self.bodies[url[len(API):]]
        if url == f"{WEB}/api/refresh":
            assert method == "POST" and headers == {"Authorization": "Bearer s3cret"}
            return self.refresh_status, b"{}"
        ticker = url.rsplit("/", 1)[-1]
        stale = self.stale_loads[ticker] > 0
        self.stale_loads[ticker] -= 1
        reads = {path: ("deadbeefdeadbeef" if stale else prod_warm.digest(body))
                 for path, body in self.bodies.items() if f"/{ticker}/" in path}
        return 200, stamp_html(reads).encode()


def test_warm_marks_then_reloads_until_every_page_agrees() -> None:
    site, lines = FakeSite({"KO": 2, "CPB": 1}), []
    assert prod_warm.warm(API, WEB, "s3cret", fetch=site, sleep=lambda s: None, out=lines.append) == 0
    assert site.calls[1] == ("POST", f"{WEB}/api/refresh")
    assert lines == [
        "marked every cached read stale; 2 companies",
        "CPB: agrees with the API (round 1)",
        "KO: agrees with the API (round 2)",
        "2 of 2 pages agree with the API",
    ]


def test_warm_fails_naming_each_page_still_stale() -> None:
    site, lines = FakeSite({"KO": 0, "CPB": 99}), []
    assert prod_warm.warm(API, WEB, "s3cret", rounds=2, fetch=site, sleep=lambda s: None, out=lines.append) == 1
    assert lines[-1].startswith("CPB: DISAGREES after 2 rounds: changes: page deadbeefdeadbeef, API ")
    assert "KO: agrees with the API (round 1)" in lines


def test_warm_stops_before_loading_pages_when_the_mark_is_refused() -> None:
    site, lines = FakeSite({"KO": 0}, refresh_status=401), []
    assert prod_warm.warm(API, WEB, "s3cret", fetch=site, sleep=lambda s: None, out=lines.append) == 1
    assert lines == ["POST /api/refresh gave 401: is REFRESH_SECRET set to the same value on the frontend?"]
    assert not any(url.startswith(f"{WEB}/company/") for _, url in site.calls)


def test_the_nightly_pipeline_warms_after_it_writes_and_fails_if_a_page_disagrees() -> None:
    workflow = yaml.safe_load((_PATH.parents[1] / ".github/workflows/pipeline.yml").read_text())
    job = workflow["jobs"]["pipeline"]
    runs = [s.get("run") for s in job["steps"]]
    warm_at = runs.index("python3 scripts/prod_warm.py")
    assert warm_at == runs.index("uv run python -m pipeline.run") + 1
    step = job["steps"][warm_at]
    assert step["if"] == "${{ env.REFRESH_SECRET != '' }}"
    assert not step.get("continue-on-error", False)
    assert job["env"]["REFRESH_SECRET"] == "${{ secrets.REFRESH_SECRET }}"


def test_warm_without_a_secret_refuses_unless_only_comparing() -> None:
    site, lines = FakeSite({"KO": 0}), []
    assert prod_warm.warm(API, WEB, None, fetch=site, sleep=lambda s: None, out=lines.append) == 1
    assert lines == ["REFRESH_SECRET is not set: cannot mark the cache stale (use --no-mark to only compare)"]
    lines.clear()
    assert prod_warm.warm(API, WEB, None, mark=False, fetch=site, sleep=lambda s: None, out=lines.append) == 0
    assert ("POST", f"{WEB}/api/refresh") not in site.calls
