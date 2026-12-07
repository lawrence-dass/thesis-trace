# Ops 27: The app's DB pool leaves room for a deploy

Status: review
Date: 2026-12-07
Issue: closes #213 (moved to M3 by Lawrence, 2026-12-07).

## Intent

Supabase's session pooler allows 15 connections. `backend/app/db.py` uses SQLAlchemy's
default pool, 5 + 10 overflow = 15 per process, so one busy API process can take every
slot. On 2026-12-07 a deploy start failed this way (`EMAXCONNSESSION` in
`alembic upgrade head`). Cap each process so the worst realistic overlap fits.

## Budget (why 3 + 2, not the finding's 5 + 5)

The finding proposed 10 per process. That leaves room for a migration beside ONE app
instance, but not for the overlap that actually happens: Render's zero-downtime deploy
runs the old instance while the new one starts, and the nightly pipeline (GitHub Actions)
builds its engine from the same `get_engine()`.

Both Render and the nightly workflow finish their migration before starting their own
API or pipeline. A migration uses one NullPool connection and disposes it on exit.
After both API versions use the cap, budget by startup phase (one nightly/ops process):

| Concurrent holders | 5 + 5 per engine | 3 + 2 per engine |
|---|---|---|
| Old API + Render migration + nightly job at its cap | 10 + 1 + 10 = 21 | 5 + 1 + 5 = 11 |
| Old API + new API + nightly job at its cap (Render migration finished) | 10 + 10 + 10 = 30 | 5 + 5 + 5 = 15 |

The current nightly pipeline closes its probe session before opening its work session,
processes one filer at a time, and checks out at most one connection at once. At that
concurrency the two phases use at most 7 and 11 connections respectively, rather than
the cap-based totals above. There is no guarantee of headroom for additional concurrent
ops/admin clients, and this is not a load test. A checkout beyond 5 waits up to
`pool_timeout` (30 s); if no connection
becomes available it raises SQLAlchemy `TimeoutError`, which the API returns as HTTP 500.

**First-rollout limitation:** the old API process still has the pre-change default cap
of 15 until it is replaced. This change cannot shrink that running pool. A saturated old
process can still reject the initial migration; Render keeps it serving if startup fails.
Verify the rollout and retry after old connections are released if necessary, rather
than assuming the new five-connection cap is already active in the old instance.

## Boundaries

- Pool sizing only. No pooler-mode change (session → transaction), no new setting.
- The migration's NullPool is unchanged.

## Acceptance criteria

1. The shared engine is created with `pool_size=3`, `max_overflow=2`, and still
   `pool_pre_ping=True`.
2. A test pins all three values as literals, and fails if either size reverts to the
   SQLAlchemy default.
3. The finding `prod_db_pool_fills_supabase_session_limit` records the fix and the budget.
4. `make test` and `make lint` pass after the last edit.

## Tasks

- [x] T1 Set the pool sizes in `app/db.py`, with the budget in a comment.
- [x] T2 Test the engine's pool configuration.
- [x] T3 Mutate each size back to the default; confirm the test fails.
- [x] T4 Update the finding; suites after the last edit.

## Verification

The tests read the pool off the engine SQLAlchemy built (`engine.sync_engine.pool`), not
the module constants, and pin the settings lookup so a developer's `.env` cannot leak in.

**Mutations** (each restored afterwards):
- `POOL_SIZE = 5` → `test_pool_holds_at_most_five_connections` fails (`5 == 3`).
- `MAX_OVERFLOW = 10` → the same test fails (`10 == 2`).
- Constants kept, `pool_size`/`max_overflow` removed from `create_async_engine` → the same
  test fails (`5 == 3`). This is the one that proves the test reads the engine.

**The pipeline's claim checked in code:** `pipeline/run.py` loops one filer at a time;
its probe session closes before the work session opens. Neither phase opens a second
session concurrently. `render.yaml` and `.github/workflows/pipeline.yml` both migrate
before starting their own service/job; `db/migrations/env.py` closes/disposes NullPool.

**After the last edit:** `make test` 1,193 passed (1,190 + 3 new), 1 existing
pending-golden warning; `make lint` clean.

## Codex review (2026-12-07)

**Verdict: approve after one should-fix wording correction and one budget nit. No
blocking runtime defect was found in the pool configuration.** All four review layers
completed; constants remain 3 and 2, pre-ping remains enabled, and NullPool is unchanged.

### Review findings

- [x] **R1, should-fix — saturation was incorrectly described as never failing.** Original
  `app/db.py:24`, this story's budget paragraph and the finding said requests wait rather
  than fail. `make py F=_scratchpad/ops27_pool_probe.py` exited 0 and reproduced
  `PASS: sixth checkout raises TimeoutError` using the configured engine's queue-pool
  class with five fake connections and a 0.02-second wait. The actual engine's unchanged
  timeout is 30 seconds. Returning a held slot allowed another checkout. No database
  connection was made. SQLAlchemy's `pool/impl.py:152–172` and `app/main.py:32–34` confirm
  timeout becomes HTTP 500. The comments were wrong; queue behavior was correct. Fixed
  the three descriptions in `58bf41a`, without adding a setting or changing error handling.
- [x] **R2, nit — the budget counted mutually exclusive startup phases.** Original table
  lines 21–30 counted the new API and its own migration together. `render.yaml` starts
  Alembic before Uvicorn; `.github/workflows/pipeline.yml` migrates before its pipeline;
  `db/migrations/env.py` closes/disposes its NullPool. Corrected the cap-based budget to
  11 during Render migration and 15 during old/new API overlap (one capped nightly job).
  The sequential pipeline has one active checkout, so those totals are 7 and 11 at its
  current concurrency. Also named the first-rollout limitation: the old process still
  has its former cap of 15. Fixed in `92f475b`; no claim of production load capacity is made.

### Acceptance and mutation evidence

- **AC 1–2:** `make test-one T=tests/test_db_pool.py` exited 0, **3 passed**. Tests inspect
  SQLAlchemy's constructed pool and compare with literal 3, 2 and True, rather than
  module constants. Settings/globals are isolated and no connection is opened by them.
- Re-ran the three original mutations plus `pool_pre_ping=False`, sequentially through
  `make test-one T=tests/test_db_pool.py`. Each exits 2 at the make layer with an assertion
  failure: reverting either size or removing the kwargs fails
  `test_pool_holds_at_most_five_connections`; disabling pre-ping fails
  `test_pool_still_pings_before_use`. The driver restores source in `finally`; final
  tests/lint and the four mutation checks are rerun after this review record's last edit.
- **AC 3:** the existing finding key records the phase budget and rollout/timeout limits.
  No new finding key or migration was introduced.
- **AC 4:** final full-suite and lint counts are reported with the review after the last
  edit. No frontend file changed, so frontend suites and page rendering do not apply.

### Review triage and limits

The blind, edge and acceptance layers' timeout reports are the same R1. The blind
review's startup-overlap and first-rollout observations are addressed by R2. A load or
bounded production-concurrency test was not added: this story pins a conservative pool
configuration, and the fake-connection probe verifies only queue behavior, not capacity.
The verification-gap layer found no missing configuration regression. Independent admin
clients, live Supabase limits, Render dashboard settings and success under production
load remain unverified. No dev/production writes, provider requests, deploy or merge.

## Review focus

- Is 5 per process enough for the API? Not load-tested; the argument is above.
- The fix is verified only when a later deploy starts while the old instance serves.
