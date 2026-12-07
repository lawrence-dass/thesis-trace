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

## Review focus

- Is 5 per process enough for the API? Not load-tested; the argument is above.
- The fix is verified only when a later deploy starts while the old instance serves.
