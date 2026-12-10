"""Production database helper: build the Supabase URL from its parts, never by hand (Ops 16).

    make prod-check            # read-only: production's revision vs the repo's head, row count
    make prod-url              # the URL to the clipboard, for Render's DATABASE_URL
    make prod-migrate YES=1    # alembic upgrade head on PRODUCTION
    make prod-recanonicalize YES=1  # re-select canonical facts from stored raw facts (Ops 32)
    make prod-rescore YES=1    # scoring.rescore on PRODUCTION
    make prod-reverse-dcf YES=1  # re-materialize every issuer's reverse DCF from stored facts (Ops 43)
    make prod-brands YES=1     # re-materialize brand figures (rows are stamped with the mapping version)
    make prod-segments YES=1   # re-materialize segment payloads and kinds (likewise)
    make prod-github-secret YES=1  # the URL into the nightly pipeline's DATABASE_URL secret
    make prod-dq-dispositions      # read-only: which data-quality rows 13.8b would change
    make prod-dq-dispositions YES=1  # write those dispositions on PRODUCTION
    make prod-filing-documents     # read-only: which filings Ops 18a would give a main document
    make prod-filing-documents YES=1  # write them on PRODUCTION, from the committed snapshot

Reads SUPABASE_PROJECT_REF and SUPABASE_DB_PASSWORD from .env (make loads it). Every line
this prints, including a child process's output and errors, has the password and project
ref replaced by *** first, so the output is safe to paste anywhere.

Why (2026-12-01 outage): a hand-built URL put the password where the project ref goes, so
Render could not log in; a bare `alembic` reached dev because .env's DATABASE_URL is
localhost; and tracebacks pasted into a chat exposed credentials. Three password resets.
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
HOST = "aws-0-us-east-1.pooler.supabase.com"
PORT = 5432  # the session pooler: migrations need it, not the transaction pooler (6543)
ACTIONS = (
    "check", "url", "migrate", "recanonicalize", "rescore", "reverse-dcf", "brands", "segments",
    "github-secret", "dq-dispositions", "filing-documents",
)
# dq-dispositions and filing-documents are dry runs unless --yes is passed, so neither is in WRITES: the
# read-only listing must run without YES=1, and only --yes turns on --apply.
WRITES = ("migrate", "recanonicalize", "rescore", "reverse-dcf", "brands", "segments", "github-secret")
REPO = "lawrence-dass/thesis-trace"  # the nightly pipeline (.github/workflows/pipeline.yml) reads its secret


def parts(env: dict[str, str] | None = None) -> tuple[str, str]:
    """The project ref and password, validated, or a stop with a reason that names neither."""
    env = os.environ if env is None else env
    ref = env.get("SUPABASE_PROJECT_REF", "").strip().strip('"')
    password = env.get("SUPABASE_DB_PASSWORD", "").strip().strip('"')
    if not re.fullmatch(r"[a-z0-9]{20}", ref):
        sys.exit(f"SUPABASE_PROJECT_REF must be the 20-character project ref (got {len(ref)} characters). Stopping.")
    if not password:
        sys.exit("SUPABASE_DB_PASSWORD is empty. Stopping.")
    return ref, password


def url(ref: str, password: str, driver: str = "postgresql+asyncpg") -> str:
    # quote(safe=""): an @, : or / in the password can no longer end the user part early.
    return f"{driver}://postgres.{ref}:{quote(password, safe='')}@{HOST}:{PORT}/postgres"


def masker(ref: str, password: str) -> Callable[[str], str]:
    """Replace every form of the secrets with ***. Longest first, so no fragment survives."""
    secrets = sorted({password, quote(password, safe=""), ref}, key=len, reverse=True)

    def mask(text: str) -> str:
        for s in secrets:
            text = text.replace(s, "***")
        return text

    return mask


def run(cmd: list[str], cwd: Path, ref: str, password: str) -> int:
    """Run a child against PRODUCTION and print its output, masked. Returns its exit code."""
    mask = masker(ref, password)
    env = {**os.environ, "DATABASE_URL": url(ref, password)}  # overrides .env's localhost
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)
    for line in (proc.stdout + proc.stderr).splitlines():
        print(mask(line))
    print(f"exit={proc.returncode}")
    return proc.returncode


def repo_head() -> str:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_current_head() or "?"


async def check(ref: str, password: str) -> None:
    import asyncpg

    mask = masker(ref, password)
    try:
        conn = await asyncpg.connect(url(ref, password, "postgresql"), statement_cache_size=0, timeout=30)
    except Exception as e:  # noqa: BLE001 - report any failure, masked
        sys.exit(f"connect failed: {type(e).__name__}: {mask(str(e))}")
    try:
        version = await conn.fetchval("select version_num from alembic_version")
        rows = await conn.fetchval("select count(*) from score_results")
    finally:
        await conn.close()
    head = repo_head()
    state = "up to date" if version == head else "BEHIND: run make prod-migrate YES=1"
    print(f"host={HOST}")
    print(f"production revision={version}, repo head={head}: {state}")
    print(f"score_results rows={rows}")


def main(argv: list[str]) -> None:
    if not argv or argv[0] not in ACTIONS:
        sys.exit(__doc__)
    action = argv[0]
    if action in WRITES and "--yes" not in argv:
        sys.exit(f"'{action}' writes to PRODUCTION. Re-run with YES=1.")
    ref, password = parts()
    if action == "url":
        subprocess.run(["pbcopy"], input=url(ref, password), text=True, check=True)
        print(f"Copied to the clipboard: postgresql+asyncpg://postgres.***:***@{HOST}:{PORT}/postgres")
    elif action == "check":
        asyncio.run(check(ref, password))
    elif action == "github-secret":
        # On stdin, never argv: the URL stays out of the process list and the shell history.
        proc = subprocess.run(
            ["gh", "secret", "set", "DATABASE_URL", "--repo", REPO],
            input=url(ref, password), text=True, capture_output=True,
        )
        mask = masker(ref, password)
        for line in (proc.stdout + proc.stderr).splitlines():
            print(mask(line))
        sys.exit(proc.returncode)
    elif action == "dq-dispositions":
        script = [sys.executable, str(ROOT / "scripts" / "disposition_data_quality.py")]
        sys.exit(run(script + (["--apply"] if "--yes" in argv else []), ROOT / "backend", ref, password))
    elif action == "filing-documents":
        # From the committed snapshot only: never --fetch, so production receives exactly
        # the documents verified on dev and makes no EDGAR request of its own.
        script = [sys.executable, str(ROOT / "scripts" / "filing_documents.py")]
        sys.exit(run(script + (["--apply"] if "--yes" in argv else []), ROOT / "backend", ref, password))
    elif action == "recanonicalize":
        # Stored raw facts only, no EDGAR request. Run prod-rescore after it.
        script = [sys.executable, str(ROOT / "scripts" / "recanonicalize.py")]
        sys.exit(run(script, ROOT / "backend", ref, password))
    elif action == "reverse-dcf":
        # Stored facts only, no network: the same module as `make reverse-dcf` on dev.
        # A changed valuation reason or input is not served until this (or the nightly
        # pipeline) re-materializes it (Ops 43).
        sys.exit(run([sys.executable, "-m", "valuation"], ROOT / "backend", ref, password))
    elif action in ("brands", "segments"):
        # Stored facts only, no network: the same modules as `make brands` / `make segments`.
        # Their rows are stamped with the mapping version and served only for the current
        # one, so after a mapping bump and prod-recanonicalize a page shows no brands or
        # segments until this (or the nightly pipeline) rebuilds them (Ops 43 review).
        sys.exit(run([sys.executable, "-m", action], ROOT / "backend", ref, password))
    elif action == "migrate":
        sys.exit(run([sys.executable, "-m", "alembic", "-c", str(ROOT / "alembic.ini"), "upgrade", "head"], ROOT, ref, password))
    else:
        sys.exit(run([sys.executable, "-m", "scoring.rescore"], ROOT / "backend", ref, password))


if __name__ == "__main__":
    main(sys.argv[1:])
