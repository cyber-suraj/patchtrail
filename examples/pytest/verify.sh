#!/usr/bin/env bash
set -euo pipefail
scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
for stage in before after; do
  mkdir "$scratch/$stage"
  cp "examples/pytest/$stage.py" "$scratch/$stage/total.py"
  cp examples/pytest/test_total.py "$scratch/$stage/"
done
mkdir -p output
test ! -e output/patchtrail-report.html
python examples/pytest/run_demo.py "$scratch/before" "$scratch/after" \
  -o output/patchtrail-report.html | tee "$scratch/result.txt"
grep -Fq '2 test identities · 1 fixed · 0 new failures' "$scratch/result.txt"
grep -Fq 'Unchanged · 1' output/patchtrail-report.html
if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
  printf '%s\n' '## PatchTrail pytest demo' 'One fixed test, one unchanged test, no new failures.' 'The attached HTML uses synthetic test data.' >> "$GITHUB_STEP_SUMMARY"
fi
