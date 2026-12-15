#!/usr/bin/env bash
# Run the deterministic static analysis tools used by /code-review.
# Each tool is optional: a missing tool is reported as SKIPPED, never installed automatically.
# Output goes to reports/tool-output/ for the AI reviewer to interpret.
#
# Usage: scripts/run_static_analysis.sh [target_dir] [--with-tests]
#   target_dir    directory to scan (default: src if it exists, else .)
#   --with-tests  also run pytest (and see TEST-9 for mutation testing with mutmut)
#                 (executes application code — run only in an isolated
#                 environment with no production credentials)
#
# Env: SEMGREP_CONFIG (default: p/python). Semgrep runs with --metrics=off.
set -uo pipefail

cd "$(dirname "$0")/.."
TARGET="${1:-}"
WITH_TESTS=0
for arg in "$@"; do [[ "$arg" == "--with-tests" ]] && WITH_TESTS=1; done
if [[ -z "$TARGET" || "$TARGET" == "--with-tests" ]]; then
  if [[ -d src ]]; then TARGET=src; else TARGET=.; fi
fi

OUT=reports/tool-output
mkdir -p "$OUT"
SUMMARY="$OUT/summary.txt"
: > "$SUMMARY"

run() { # name, outfile, command...
  local name="$1" outfile="$2"; shift 2
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "SKIPPED  $name (not installed)" | tee -a "$SUMMARY"
    return
  fi
  "$@" > "$OUT/$outfile" 2>&1
  local rc=$?
  echo "RAN      $name (exit $rc) -> $OUT/$outfile" | tee -a "$SUMMARY"
}

echo "Target: $TARGET" | tee -a "$SUMMARY"
run bandit    bandit.json    bandit -r "$TARGET" -f json -c pyproject.toml
run ruff      ruff.json      ruff check "$TARGET" --output-format json
run ruff      ruff-format.txt ruff format --check --diff "$TARGET"
run pip-audit pip-audit.json pip-audit -f json
run checkov   checkov.json   checkov -d "$TARGET" -o json --quiet
run semgrep   semgrep.json   semgrep scan --config "${SEMGREP_CONFIG:-p/python}" --metrics=off --json "$TARGET"
run gitleaks  gitleaks.json  gitleaks detect --source . --no-banner --redact --report-format json --report-path "$OUT/gitleaks.json"

if [[ $WITH_TESTS -eq 1 ]]; then
  run pytest pytest.txt pytest -q
else
  echo "SKIPPED  pytest (pass --with-tests to run)" | tee -a "$SUMMARY"
fi

echo "Done. Findings are raw tool output; the reviewer must verify them."
