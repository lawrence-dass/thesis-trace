#!/usr/bin/env bash
# `make check`: the five pre-review checks in one command, with one summary line each.
#
# Why one command: Ops 39b ran four of the five and CI caught the fifth; Ops 38 changed only
# a backend spec and broke two frontend tests. "Frontend checks if the frontend changed" is
# the wrong rule, so this runs all five every time, and keeps going past a failure so one
# run reports everything. A failing check's last lines are printed; the full logs stay in
# the directory named at the end, so nobody re-runs a three-minute suite to read an error.
#
# Exit status is non-zero if any check failed.
set -u

# The regular test target accepts pytest filters. A pre-review check must run the full suite.
if [[ -n "${ARGS:-}" || -n "${PYTEST_ADDOPTS:-}" ]]; then
  echo "Refusing filtered make check. Run make check with ARGS and PYTEST_ADDOPTS unset." >&2
  exit 1
fi

root="$(cd "$(dirname "$0")/.." && pwd)"
logs="$(mktemp -d "${TMPDIR:-/tmp}/thesistrace-check.XXXXXX")"
failed=0
summary=""

# The count a check reports, read from its own output.
count() {
  case "$1" in
    test) grep -Eo '[0-9]+ (passed|failed|error)[^=]*' "$2" | tail -1 | sed -E 's/ in [0-9.]+s.*//' ;;
    web-test) grep -E '^[[:space:]]*Tests[[:space:]]' "$2" | tail -1 | sed -E 's/^[[:space:]]*Tests[[:space:]]+//' ;;
    lint) grep -E 'All checks passed|Found [0-9]+ error' "$2" | tail -1 ;;
    web-types) grep -Ec 'error TS[0-9]+' "$2" | sed -E 's/^1$/1 type error/; s/^([0-9]+)$/\1 type errors/' ;;
    web-lint) grep -Eo '[0-9]+ problems? \([0-9]+ errors?' "$2" | tail -1 | sed -E 's/\($//; s/ \(/, /' ;;
  esac
}

run() {
  local name="$1" log="$logs/$1.log" result
  printf '%-10s running...\n' "$name"
  if make --no-print-directory -C "$root" "$name" >"$log" 2>&1; then
    result="pass"
  else
    result="FAIL"
    failed=1
    echo "---- $name: last 25 lines ($log) ----"
    tail -25 "$log"
    echo "----"
  fi
  local detail
  detail="$(count "$name" "$log")"
  # eslint and tsc print nothing on success, so a passing one has no count to show.
  if [ "$result" = "pass" ] && [ "$name" = "web-lint" -o "$name" = "web-types" ]; then
    detail="clean"
  fi
  summary+="$(printf '%-10s %-4s  %s' "$name" "$result" "$detail")"$'\n'
}

run test
run lint
run web-test
run web-lint
run web-types

echo
echo "== make check =="
printf '%s' "$summary"
echo "logs: $logs"
exit "$failed"
