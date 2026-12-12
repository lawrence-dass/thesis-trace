"""Bring every company page up to date with the API, then prove it (Ops 47, #255).

Run as `make prod-warm` after the production data steps (after `make prod-reverse-dcf`),
and by the nightly pipeline after it writes. GETs only, apart from one POST that marks
cached reads stale; it writes no data and purges nothing.

1. Wake the API (a sleeping free-tier instance takes ~45 s) and list the covered companies.
2. POST /api/refresh on the frontend: every cached API read is marked stale, never deleted.
   The next visit is served the old copy and starts a background refresh.
3. Load each company page once, so the refreshes start.
4. In rounds, reload each page that does not yet agree, and compare its read stamp with
   the API. The page lists `path=digest` for every API response it rendered from
   (components/ReadStamp.tsx); the digest is over the response bytes, which the cache
   stores unchanged, so a stamp equals the API's current digest exactly when that read
   is current. A stale overview, explanation, citation map or change list each fails,
   and so does a page that rendered without one of them.

Exits non-zero if any page still disagrees after the last round. Prints no secret.

ARGS: --api URL --web URL (defaults: production), --tickers KO,CPB, --rounds N, --wait S,
--no-mark (compare only; skip step 2).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from html.parser import HTMLParser

PROD_API = "https://thesis-trace.onrender.com"
PROD_WEB = "https://thesis-trace.vercel.app"
SECRET_ENV = "REFRESH_SECRET"
STAMP_ID = "tt-reads"  # components/ReadStamp.tsx READ_STAMP_ID
# Each company page's own reads. A page missing one rendered a fallback for it.
COMPANY_READS = ("overview", "citations", "explanation", "changes")


def digest(body: bytes) -> str:
    """First 16 hex characters of the body's SHA-256: lib/api.ts readDigest."""
    return hashlib.sha256(body).hexdigest()[:16]


class _StampParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.value: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = dict(attrs)
        if found.get("id") == STAMP_ID and self.value is None:
            self.value = found.get("data-reads") or ""


def parse_stamp(html: str) -> dict[str, str] | None:
    """{path: digest} from the page's read stamp; None when the page has no stamp."""
    parser = _StampParser()
    parser.feed(html)
    if parser.value is None:
        return None
    reads: dict[str, str] = {}
    for pair in filter(None, parser.value.split(";")):
        path, _, value = pair.rpartition("=")
        reads[path] = value
    return reads


def disagreements(ticker: str, stamp: dict[str, str] | None, current: Callable[[str], str]) -> list[str]:
    """Why this page is not current: an empty list means it agrees with the API."""
    if stamp is None:
        return ["no read stamp on the page"]
    problems = []
    for read in COMPANY_READS:
        if f"/api/companies/{ticker}/{read}" not in stamp:
            problems.append(f"{read}: not rendered")
    for path, page_digest in sorted(stamp.items()):
        api_digest = current(path)
        if page_digest != api_digest:
            problems.append(f"{path.rsplit('/', 1)[-1]}: page {page_digest}, API {api_digest}")
    return problems


Fetch = Callable[..., tuple[int, bytes]]


def http(url: str, *, method: str = "GET", headers: dict[str, str] | None = None,
         timeout: float = 120) -> tuple[int, bytes]:
    request = urllib.request.Request(url, method=method, headers={"User-Agent": "thesistrace-prod-warm", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


def warm(api: str, web: str, secret: str | None, *, tickers: Iterable[str] | None = None,
         rounds: int = 6, wait: float = 10, mark: bool = True, fetch: Fetch = http,
         sleep: Callable[[float], None] = time.sleep, out: Callable[[str], None] = print) -> int:
    status, body = fetch(f"{api}/api/companies", timeout=180)
    if status != 200:
        out(f"API not answering: GET /api/companies gave {status}")
        return 1
    tickers = list(tickers or [c["ticker"] for c in json.loads(body)])

    if mark:
        if not secret:
            out(f"{SECRET_ENV} is not set: cannot mark the cache stale (use --no-mark to only compare)")
            return 1
        status, _ = fetch(f"{web}/api/refresh", method="POST", headers={"Authorization": f"Bearer {secret}"})
        if status != 200:
            out(f"POST /api/refresh gave {status}: is {SECRET_ENV} set to the same value on the frontend?")
            return 1
        out(f"marked every cached read stale; {len(tickers)} companies")

    api_digests: dict[str, str] = {}

    def current(path: str) -> str:
        if path not in api_digests:
            status, body = fetch(f"{api}{path}")
            api_digests[path] = digest(body) if status == 200 else f"HTTP {status}"
        return api_digests[path]

    def page(ticker: str) -> tuple[int, str]:
        status, body = fetch(f"{web}/company/{ticker}")
        return status, body.decode("utf-8", "replace")

    for ticker in tickers:  # the first visit after the mark starts the refreshes
        page(ticker)

    pending: dict[str, list[str]] = {t: ["not checked"] for t in tickers}
    for round_number in range(1, rounds + 1):
        sleep(wait)
        for ticker in list(pending):
            status, html = page(ticker)
            problems = [f"page HTTP {status}"] if status != 200 else disagreements(ticker, parse_stamp(html), current)
            if problems:
                pending[ticker] = problems
            else:
                del pending[ticker]
                out(f"{ticker}: agrees with the API (round {round_number})")
        if not pending:
            out(f"{len(tickers)} of {len(tickers)} pages agree with the API")
            return 0
    for ticker, problems in pending.items():
        out(f"{ticker}: DISAGREES after {rounds} rounds: " + "; ".join(problems))
    return 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="prod_warm")
    parser.add_argument("--api", default=PROD_API)
    parser.add_argument("--web", default=PROD_WEB)
    parser.add_argument("--tickers", help="comma-separated; default: every company the API lists")
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--wait", type=float, default=10)
    parser.add_argument("--no-mark", action="store_true")
    args = parser.parse_args(argv)
    return warm(
        args.api.rstrip("/"), args.web.rstrip("/"), os.environ.get(SECRET_ENV),
        tickers=args.tickers.split(",") if args.tickers else None,
        rounds=args.rounds, wait=args.wait, mark=not args.no_mark,
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
