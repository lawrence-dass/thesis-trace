# ThesisTrace task runner.
#
# Every target is one token to a permission checker (`Bash(make *)` covers them
# all), which is the point: 47% of this project's shell calls were chains like
# `set -a && source ../.env && set +a && uv run pytest`, and a permission rule is
# a PREFIX match — it can never match a chain whose first segment is `set -a`.
# The .env sourcing that forced those chains now lives here, paid once.
#
# `make` with no target lists what is available.

# Overridable so a second worktree can serve beside the first:
# `make api API_PORT=8011` and `make web WEB_PORT=3011 API_PORT=8011`. Never 8000 (riskpulse).
# Defaults BEFORE the block below, which defines every user value (`?=` skips a defined one).
API_PORT ?= 8001
WEB_PORT ?= 3001

# User-supplied values never become shell code (Ops 35 review, 2026-12-07). Holes closed:
# (1) Make EXPANDS a command-line value, so `ARGS='$(shell ...)'` ran inside Make itself.
#     `$(value ...)` keeps each as literal text. This block MUST stay above every
#     `$(shell ...)`: since GNU Make 4.4 a `$(shell ...)` call expands every exported
#     variable into its environment, and command-line values are exported, so the
#     `ROOT := $(shell pwd)` below ran the value on Linux/CI before a later fix could.
# (2) A recipe that pasted `$(ARGS)` into its command line let `;`, quotes and backticks
#     become commands; exported, each is read by the shell as data (`$$ARGS`).
# `Bash(make *)` pre-approves every target, so this is what stands between a crafted
# value and a command that runs without a prompt. Add any new user value here.
USER_VARS := ARGS F T Q M YES APPLY API_PORT WEB_PORT NAME
$(foreach v,$(USER_VARS),$(eval override $(v) := $$(value $(v))))
export $(USER_VARS)

ROOT := $(shell pwd)
LOADENV := set -a && . $(ROOT)/.env && set +a
DC := thesistrace-pg

.DEFAULT_GOAL := help
.PHONY: help check test test-one lint api web web-lint web-test web-build web-start web-types \
        migrate migration db-up db-down psql pipeline brands segments reverse-dcf rescore py fmt \
        prod-check prod-url prod-migrate prod-rescore prod-warm prod-github-secret \
        worktree worktree-rm wait-up

help:  ## List targets
	@grep -hE '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

# Before any review handoff, and as a reviewer's last step. All five, whatever changed:
# a backend spec change broke two frontend tests in Ops 38. See scripts/check.sh.
check:  ## All five pre-review checks (test, lint, web-test, web-lint, web-types): one summary
	@bash scripts/check.sh

# --- backend ---------------------------------------------------------------

# The authoritative guard lives in backend/tests/conftest.py, which compares what the
# two URLs POINT AT (host, port, database) rather than their text and refuses beside the
# drop_all itself — a direct `pytest` never reaches a make target. This is the cheap
# early check; both are needed.
test:  ## Backend tests (refuses to run against the dev database)
	@$(call safe)
	@cd backend && $(LOADENV) && \
	if [ -z "$$TEST_DATABASE_URL" ]; then \
	  echo "refusing: TEST_DATABASE_URL is not set — the teardown drops every table."; \
	  exit 1; \
	fi; \
	set -f; uv run pytest -q $$ARGS

test-one:  ## One test file or node: make test-one T=tests/test_foo.py::test_bar
	@if [ -z "$$T" ]; then echo "usage: make test-one T=tests/test_x.py::test_y"; exit 1; fi
	@$(MAKE) test ARGS="$$T"

lint:  ## ruff check (matches CI)
	@cd backend && uv run ruff check .

fmt:  ## ruff format
	@cd backend && uv run ruff format .

api:  ## Backend on :8001 — NOT :8000, which is the riskpulse dev server
	@cd backend && $(LOADENV) && uv run uvicorn app.main:app --port "$$API_PORT" --reload

pipeline:  ## Batch pipeline (LIVE EDGAR, Tiingo, Bank of Canada fetches — name every CIK first); ARGS="NVDA SHOP" for some
	@$(call safe)
	@cd backend && $(LOADENV) && set -f && uv run python -m pipeline.run $$ARGS

brands:  ## Materialize per-brand figures from stored facts (no network fetch)
	@cd backend && $(LOADENV) && uv run python -m brands

segments:  ## Materialize per-segment payloads from stored facts (no network fetch)
	@cd backend && $(LOADENV) && uv run python -m segments

reverse-dcf:  ## Materialize every issuer's reverse DCF from stored facts (no network fetch)
	@cd backend && $(LOADENV) && uv run python -m valuation

rescore:  ## Re-score every issuer from stored facts (no network fetch); ARGS="<cik> ..." for some
	@cd backend && $(LOADENV) && set -f && uv run python -m scoring.rescore $$ARGS

dq-dispositions:  ## Data-quality dispositions on dev (13.8b): dry run; APPLY=1 writes; ARGS=--report|--evidence
	@$(MAKE) --no-print-directory py F=scripts/disposition_data_quality.py ARGS="$(if $(filter 1,$(APPLY)),--apply) $$ARGS"

filing-documents:  ## Filings' main documents on dev (Ops 18a): dry run; APPLY=1 writes; ARGS=--fetch (LIVE EDGAR, name every CIK first)
	@$(MAKE) --no-print-directory py F=scripts/filing_documents.py ARGS="$(if $(filter 1,$(APPLY)),--apply) $$ARGS"

py:  ## Run a script with the backend env: make py F=scripts/recanonicalize.py
	@$(call safe)
	@if [ ! -f "$(ROOT)/$$F" ]; then echo "no such script: $$F"; exit 1; fi
	@cd backend && $(LOADENV) && set -f && uv run python "$(ROOT)/$$F" $$ARGS

permissions-audit:  ## Manual approvals in the newest session, by command shape (ARGS="--list")
	@$(call safe)
	@set -f; python3 $(ROOT)/scripts/permission_audit.py $$ARGS

# --- worktrees (CLAUDE.md Git rule 5) ----------------------------------------
# One target per story checkout, so setting one up is never a chain of prompts. Always
# under the MAIN checkout's .worktrees/, also when run from inside another worktree.
define worktree_paths
	common=$$(git rev-parse --path-format=absolute --git-common-dir) || exit 1; \
	main=$$(dirname "$$common"); dir="$$main/.worktrees/$$NAME"
endef
define valid_name
	case "$$NAME" in \
	  ''|-*|*[![:lower:][:digit:]-]*) echo "usage: make $@ NAME=<lowercase-words-and-dashes>, e.g. NAME=ops-45-dcf-label"; exit 1;; \
	esac
endef

worktree:  ## New story checkout from origin/main: make worktree NAME=ops-45-dcf-label (branch, .env link, npm ci, uv sync)
	@$(call valid_name)
	@$(worktree_paths); prefix="claude/$$NAME-"; \
	if [ -e "$$dir" ] || [ -L "$$dir" ]; then \
	  if [ "$$(git -C "$$dir" rev-parse --show-toplevel 2>/dev/null)" != "$$dir" ] || \
	     [ "$$(git -C "$$dir" rev-parse --path-format=absolute --git-common-dir)" != "$$common" ]; then \
	    echo "refusing to reuse $$dir: it is not a worktree of this repository"; exit 1; \
	  fi; \
	  branch=$$(git -C "$$dir" branch --show-current) || exit 1; \
	  case "$$branch" in \
	    "$$prefix"[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]) ;; \
	    *) echo "refusing to reuse $$dir: unexpected branch $$branch"; exit 1;; \
	  esac; \
	else \
	  branch="$$prefix$$(date +%Y-%m-%d)"; \
	  git -C "$$main" fetch -q origin && \
	  git -C "$$main" worktree add -q "$$dir" -b "$$branch" origin/main || exit 1; \
	fi; \
	if [ "$$(readlink "$$dir/.env")" != "../../.env" ]; then \
	  if [ -e "$$dir/.env" ] || [ -L "$$dir/.env" ]; then \
	    echo "refusing to replace $$dir/.env"; exit 1; \
	  fi; \
	  ln -s ../../.env "$$dir/.env" || exit 1; \
	fi; \
	(cd "$$dir/frontend" && npm ci --no-audit --no-fund --loglevel=error) && \
	(cd "$$dir/backend" && uv sync -q) && \
	echo "ready: $$dir on $$branch"

# Discard only Next's exact generated import changes, and only in an otherwise clean
# worktree. Git refuses to remove a checkout with any other uncommitted work. `next dev`
# writes the `.next/dev/types` imports and `next build` / type generation the `.next/types`
# ones; main commits the dev form, so either direction counts as generated.
worktree-rm:  ## Remove a merged story checkout: make worktree-rm NAME=ops-45-dcf-label (keeps the branch)
	@$(call valid_name)
	@$(worktree_paths); file=frontend/next-env.d.ts; \
	if [ "$$(git -C "$$dir" rev-parse --show-toplevel 2>/dev/null)" = "$$dir" ] && \
	   [ "$$(git -C "$$dir" rev-parse --path-format=absolute --git-common-dir)" = "$$common" ] && \
	   [ -f "$$dir/$$file" ] && [ ! -L "$$dir/$$file" ]; then \
	  changes=$$(git -C "$$dir" status --porcelain -- . ":(exclude)$$file") && [ -z "$$changes" ] && \
	  git -C "$$dir" diff --cached --quiet -- "$$file" && \
	  mode_changes=$$(git -C "$$dir" diff --summary -- "$$file") && [ -z "$$mode_changes" ] && \
	  norm='s#^import "\./\.next/dev/types/(routes|root-params)\.d\.ts";$$#import "./.next/types/\1.d.ts";#' && \
	  generated=$$(mktemp) && sed -E "$$norm" "$$dir/$$file" > "$$generated" && \
	  if git -C "$$dir" show "HEAD:$$file" | sed -E "$$norm" | cmp -s - "$$generated"; then \
	    git -C "$$dir" restore --worktree -- "$$file"; \
	  fi; \
	  rm -f "$$generated"; \
	fi; \
	git -C "$$main" worktree remove "$$dir" && echo "removed: $$dir"

# Start `make api` and `make web` in the background first; this replaces an `until curl`
# loop typed by hand, which auto mode always escalates to a manual approval.
wait-up:  ## Wait up to 2 min for make api (API_PORT) and make web (WEB_PORT) to answer
	@for port in "$$API_PORT" "$$WEB_PORT"; do \
	  case "$$port" in ''|*[!0-9]*|??????*) echo "API_PORT and WEB_PORT must be valid TCP ports"; exit 1;; esac; \
	  if [ "$$port" -lt 1 ] || [ "$$port" -gt 65535 ]; then \
	    echo "API_PORT and WEB_PORT must be valid TCP ports"; exit 1; \
	  fi; \
	done; \
	deadline=$$(($$(date +%s) + 120)); \
	probe() { \
	  remaining=$$((deadline - $$(date +%s))); \
	  [ "$$remaining" -gt 0 ] || return 1; \
	  if [ "$$remaining" -gt 3 ]; then remaining=3; fi; \
	  curl --noproxy localhost --fail --silent --max-time "$$remaining" -o /dev/null "$$1"; \
	}; \
	while [ "$$(date +%s)" -lt "$$deadline" ]; do \
	  if probe "http://localhost:$$API_PORT/health" && probe "http://localhost:$$WEB_PORT/"; then \
	    echo "up: api :$$API_PORT, web :$$WEB_PORT"; exit 0; \
	  fi; \
	  if [ "$$(date +%s)" -lt "$$deadline" ]; then sleep 1; fi; \
	done; \
	echo "not up after 120s: api :$$API_PORT, web :$$WEB_PORT"; exit 1

# --- database --------------------------------------------------------------

db-up:  ## Start the Postgres container
	@docker start $(DC) || docker run -d --name $(DC) -p 5432:5432 \
	  -e POSTGRES_PASSWORD=devpass -v thesistrace-pgdata:/var/lib/postgresql/data postgres:17

db-down:  ## Stop the Postgres container (data survives)
	@docker stop $(DC)

psql:  ## Query the dev database: make psql Q="select 1"
	@docker exec $(DC) psql -U postgres -d thesistrace -c "$$Q"

# A second, friendlier line: every legitimate ARGS, F or T is a path, a pytest node id, a
# CIK or a flag, so a shell metacharacter is a mistake. Recipes already read these as data
# (see USER_VARS above), so this check is not what makes them safe. It reads the values
# from the environment and never prints them: the first version pasted the value into
# its own `case '...'` and its refusal message, so a quote or backtick in it ran as code
# even while it was being refused (Ops 35 review).
define safe
	for value in "$$ARGS" "$$F" "$$T"; do \
	  case "$$value" in \
	    *[\;\&\|\`\$$\(\)\<\>\!\'\"]*) \
	      echo "refusing: ARGS, F or T contains a shell metacharacter"; exit 1;; \
	  esac; \
	done
endef

migrate:  ## alembic upgrade head (run from the repo root, as CI does)
	@$(LOADENV) && uv run --project backend alembic upgrade head

# PRODUCTION (Ops 16). The URL is built from SUPABASE_PROJECT_REF + SUPABASE_DB_PASSWORD in
# .env, never typed; every line printed is masked. Writes need YES=1. After a manual Render
# deploy of a PR with a migration: prod-check, then prod-migrate YES=1 (scripts/prod_db.py).
PROD_DB = $(MAKE) --no-print-directory py F=scripts/prod_db.py
REQUIRE_YES = if [ "$$YES" != "1" ]; then echo "$@ writes to PRODUCTION: re-run as make $@ YES=1"; exit 1; fi

prod-check:  ## PRODUCTION, read-only: revision vs repo head, row count (masked)
	@$(PROD_DB) ARGS=check

prod-url:  ## PRODUCTION DB URL to the clipboard, for Render's DATABASE_URL (never printed)
	@$(PROD_DB) ARGS=url

prod-migrate:  ## PRODUCTION: alembic upgrade head (YES=1)
	@$(REQUIRE_YES)
	@$(PROD_DB) ARGS="migrate --yes"

prod-recanonicalize:  ## PRODUCTION: re-select canonical facts from stored raw facts, no network (YES=1); then prod-rescore
	@$(REQUIRE_YES)
	@$(PROD_DB) ARGS="recanonicalize --yes"

prod-rescore:  ## PRODUCTION: rescore every issuer from stored facts (YES=1)
	@$(REQUIRE_YES)
	@$(PROD_DB) ARGS="rescore --yes"

prod-reverse-dcf:  ## PRODUCTION: re-materialize every issuer's reverse DCF from stored facts, no network (YES=1)
	@$(REQUIRE_YES)
	@$(PROD_DB) ARGS="reverse-dcf --yes"

prod-brands:  ## PRODUCTION: re-materialize brand figures from stored facts, after a mapping bump (YES=1)
	@$(REQUIRE_YES)
	@$(PROD_DB) ARGS="brands --yes"

prod-segments:  ## PRODUCTION: re-materialize segment payloads and kinds, after a mapping bump (YES=1)
	@$(REQUIRE_YES)
	@$(PROD_DB) ARGS="segments --yes"

# Last step of every production run (Ops 47, #255): without it, pages keep pre-run figures
# for up to an hour. Needs REFRESH_SECRET in .env, equal to the one set in Vercel.
prod-warm:  ## PRODUCTION pages: mark cached reads stale (no purge), reload, check all agree with the API
	@$(MAKE) --no-print-directory py F=scripts/prod_warm.py

prod-dq-dispositions:  ## PRODUCTION data-quality dispositions (13.8b): dry run; YES=1 writes
	@$(PROD_DB) ARGS="dq-dispositions $(if $(filter 1,$(YES)),--yes)"

prod-filing-documents:  ## PRODUCTION filings' main documents from the committed snapshot (Ops 18a): dry run; YES=1 writes
	@$(PROD_DB) ARGS="filing-documents $(if $(filter 1,$(YES)),--yes)"

prod-github-secret:  ## PRODUCTION URL into the nightly pipeline's DATABASE_URL secret (YES=1)
	@$(REQUIRE_YES)
	@$(PROD_DB) ARGS="github-secret --yes"

migration:  ## New revision: make migration M="add widgets table"
	@if [ -z "$$M" ]; then echo 'usage: make migration M="what it does"'; exit 1; fi
	@$(LOADENV) && uv run --project backend alembic revision -m "$$M"

# --- frontend --------------------------------------------------------------

web:  ## Frontend on :3001, pointed at the :8001 backend
	@cd frontend && NEXT_PUBLIC_API_BASE_URL="http://localhost:$$API_PORT" npm run dev -- --port "$$WEB_PORT"

web-lint:  ## eslint
	@cd frontend && npm run lint

web-test:  ## vitest run
	@cd frontend && npm test

web-types:  ## tsc --noEmit
	@cd frontend && npx tsc --noEmit

web-build:  ## Production build against API_PORT (default :8001)
	@cd frontend && NEXT_PUBLIC_API_BASE_URL="http://localhost:$$API_PORT" npm run build

# The data cache only behaves like production in a production build: `next dev` refetches.
web-start:  ## Serve the last `make web-build` on WEB_PORT (cache behaves as in production)
	@cd frontend && npx next start --port "$$WEB_PORT"
