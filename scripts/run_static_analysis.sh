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
#      PIP_AUDIT_REQUIREMENTS  space-separated requirements/lock files to audit (default: every
#                              requirements*.txt and requirements*.lock directly in the target)
#      SCAN_IMAGES             space-separated container images to scan with Trivy or Grype
#
# CVE scanning (SEC-D1, SEC-D5..D10) never executes code from the target: pip-audit runs with
# --no-deps --disable-pip on fully pinned files only, because resolving unpinned requirements
# would build and run package code. Unpinned files are reported, not resolved.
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
  "$@" > "$OUT/$outfile" 2> "$OUT/$outfile.stderr"
  local rc=$?
  [[ -s "$OUT/$outfile.stderr" ]] || rm -f "$OUT/$outfile.stderr"
  echo "RAN      $name (exit $rc) -> $OUT/$outfile" | tee -a "$SUMMARY"
}

echo "Target: $TARGET" | tee -a "$SUMMARY"
run bandit    bandit.json    bandit -r "$TARGET" -f json -c pyproject.toml
run ruff      ruff.json      ruff check "$TARGET" --output-format json
run ruff      ruff-format.txt ruff format --check --diff "$TARGET"

# --- CVE scanning -------------------------------------------------------------------------
is_pinned() { # every requirement line pins an exact version (name==x.y)
  awk '
    /^[[:space:]]*(#|$)/ { next }            # comments and blank lines
    /^[[:space:]]*-/ { next }                 # options and --hash continuation lines
    { sub(/[[:space:]]*#.*/, ""); sub(/[[:space:]]*\\$/, ""); if ($0 !~ /==/) bad=1 }
    END { exit bad }
  ' "$1"
}
if [[ -n "${PIP_AUDIT_REQUIREMENTS:-}" ]]; then
  read -r -a REQ_FILES <<< "$PIP_AUDIT_REQUIREMENTS"
else
  REQ_FILES=()
  for f in "$TARGET"/requirements*.txt "$TARGET"/requirements*.lock; do
    [[ -f "$f" ]] && REQ_FILES+=("$f")
  done
fi
if [[ ${#REQ_FILES[@]} -eq 0 ]]; then
  echo "SKIPPED  pip-audit (no requirements or lock file in $TARGET; SEC-D5 expects a lockfile)" \
    | tee -a "$SUMMARY"
fi
for f in "${REQ_FILES[@]}"; do
  out="pip-audit-$(basename "$f").json"
  if is_pinned "$f"; then
    run pip-audit "$out" pip-audit -r "$f" --no-deps --disable-pip -f json
  else
    echo "SKIPPED  pip-audit $f (not fully pinned with ==; SEC-D5 — not resolved, as that runs package code)" \
      | tee -a "$SUMMARY"
  fi
done
if command -v trivy >/dev/null 2>&1; then
  run trivy trivy-fs.json trivy fs --scanners vuln,misconfig --format json --quiet "$TARGET"
  for img in ${SCAN_IMAGES:-}; do
    run trivy "trivy-image-${img//[^A-Za-z0-9._-]/_}.json" trivy image --format json --quiet "$img"
  done
elif command -v grype >/dev/null 2>&1; then
  run grype grype-dir.json grype "dir:$TARGET" -o json
  for img in ${SCAN_IMAGES:-}; do
    run grype "grype-image-${img//[^A-Za-z0-9._-]/_}.json" grype "$img" -o json
  done
else
  echo "SKIPPED  trivy/grype (neither installed; lockfile, Dockerfile and image CVE scan not run)" \
    | tee -a "$SUMMARY"
fi
# ------------------------------------------------------------------------------------------

run checkov   checkov.json   checkov -d "$TARGET" -o json --quiet
run semgrep   semgrep.json   semgrep scan --config "${SEMGREP_CONFIG:-p/python}" --metrics=off --json "$TARGET"
run gitleaks  gitleaks.json  gitleaks detect --source . --no-banner --redact --report-format json --report-path "$OUT/gitleaks.json"

if [[ $WITH_TESTS -eq 1 ]]; then
  run pytest pytest.txt pytest -q
else
  echo "SKIPPED  pytest (pass --with-tests to run)" | tee -a "$SUMMARY"
fi

echo "Done. Findings are raw tool output; the reviewer must verify them."
