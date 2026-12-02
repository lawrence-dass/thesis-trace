# Ops 16: A backend deploy can't run ahead of its schema

Status: in-progress
Date: 2026-12-01
Records: `deploy_order_not_enforced` (engineering-findings.yaml, new).
Scope: deploy tooling only. No product code, no figure.

## Why

The 2026-12-01 outage (about two hours):
1. #177's backend was deployed by hand without its migration, so every company page 500'd
   (`ProgrammingError`). `/health` stayed 200, because it touches no table.
2. Running the migration from a laptop reached dev, not production: `.env`'s DATABASE_URL is
   localhost, and nothing showed which database a command would hit.
3. Hand-built Supabase URLs put the password where the project ref goes (Render then could
   not log in at all), and tracebacks pasted into chat exposed credentials. Three resets.
4. Separately, Vercel shipped #178's frontend on merge while the backend was hours behind
   (Render auto-deploy is off), so Piotroski rendered as an all-dash formula table.

`scripts/prod_db.py`, written during the recovery, ended it in six verified steps. This story
makes it and the deploy order permanent.

## Decisions (Lawrence, 2026-12-01)
- **Migrate on start.** Render's pre-deploy command is paid-only (render.com/docs/deploys)
  and the backend is on the free plan. The start command runs `alembic upgrade head` before
  uvicorn: a failed migration fails the deploy and Render keeps the old version serving. The
  free plan runs one instance, so two instances never migrate at once.
- **Auto-deploy on** for the backend (a dashboard setting), safe only with the above.

## Acceptance criteria

1. `scripts/prod_db.py` is in the repo with `make prod-check`, `make prod-url`,
   `make prod-migrate YES=1` and `make prod-rescore YES=1`. Writes refuse to run without
   `YES=1`.
2. The URL is built from `SUPABASE_PROJECT_REF` + `SUPABASE_DB_PASSWORD`. The ref must be 20
   lowercase letters/digits; the password is percent-escaped, so `@`, `:` and `/` cannot end
   the user part early.
3. Every line the script prints, including a child process's output and errors, has the
   password (raw and escaped) and the ref replaced by `***`.
4. `alembic.ini` resolves its paths from its own location (`%(here)s`), so
   `alembic -c ../alembic.ini` works from `backend/` (Render's root dir) as well as from the
   repo root (CI, `make migrate`).
5. `render.yaml`'s startCommand migrates, then serves.
6. Tests pin AC 1-3 with literal values (`backend/tests/test_prod_db.py`).
7. `project-context.md` states the deploy order; `deploy_order_not_enforced` records the
   outage and the two follow-ups not done here: a `/health` that touches a table, and a
   Piotroski/Sloan layout for a missing `signal_kind`.
8. **Production**, guided (dashboard settings Lawrence changes): the live service's Start
   Command matches AC 5, and auto-deploy is on. Verified by one read-only GET and
   `make prod-check`.

## Tasks
- [x] AC 1-3: script + make targets. Added mid-story: `make prod-github-secret YES=1`. The
      nightly pipeline (GitHub Actions) holds its own copy of the URL, stale since the
      resets; the target sets it from stdin, never argv.
- [x] AC 4: alembic.ini `%(here)s`. From `backend/`: `heads` finds e7b2c4a91f05, and
      `current` against dev imports the app and reads dev's known 13.5b stamp. From the
      root (CI, `make migrate`): `heads` unchanged.
- [x] AC 5: render.yaml.
- [x] AC 6: 12 tests in `test_prod_db.py`; 10/10 mutations caught (PR body).
- [x] AC 7: project-context.md + `deploy_order_not_enforced` (+ CURATED_SECTIONS).
- [x] Pre-review checks: `make test` 811 passed, `make lint` 0, ruff on the script 0.
- [ ] AC 8: guided dashboard change (Start Command, auto-deploy) and the pipeline secret,
      verified.
