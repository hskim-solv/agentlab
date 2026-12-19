#!/usr/bin/env bash
# Usage: bash examples/spec-gap/repro.sh AGENTLAB_ROOT OUT_DIR
set -euo pipefail
ROOT="$1"; OUT="$2"
rm -rf "$OUT"; mkdir -p "$OUT"
cp -r "$ROOT/examples/spec-gap" "$OUT/spec-gap"
R="$OUT/spec-gap/repo"
git -C "$R" init -q -b main
git -C "$R" -c user.email=a@example.test -c user.name=lab add .
git -C "$R" -c user.email=a@example.test -c user.name=lab commit -qm base
C=$(git -C "$R" rev-parse HEAD)
T="$OUT/spec-gap/tasks/discount"
sed -i "s|BASE_COMMIT|$C|; s|examples/spec-gap/repo|$R|; s|ACCEPTANCE_DIR|$T/acceptance|" "$T/task.yaml"
sed -i "s|examples/spec-gap/tasks/discount|$T|" "$OUT/spec-gap/experiments/spec-gap.yaml"
cd "$OUT"
PYTHONPATH="$ROOT/src" python3 -m agentlab run "$OUT/spec-gap/experiments/spec-gap.yaml"
echo "--- report.md"; cat results/spec-gap/report.md
echo "--- runs (run_id success eval_exit)"; python3 -c "
import json
for l in open('results/spec-gap/runs.jsonl'):
    r=json.loads(l); print(r['run_id'], r['success'], r['eval_exit_code'], r.get('acceptance_exit_code'), r.get('requirement_met'))"
