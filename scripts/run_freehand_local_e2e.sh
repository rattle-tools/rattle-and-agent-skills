#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

command -v freehand >/dev/null 2>&1 || { echo "FreeHand is not installed. Run scripts/setup_local_e2e.sh and select FreeHand." >&2; exit 1; }
test -x "$ROOT/.poc/policy_gate" || { echo "Run scripts/setup_local_e2e.sh first." >&2; exit 1; }
docker image inspect rattle-policy-runtime:local >/dev/null 2>&1 || { echo "Run scripts/setup_local_e2e.sh first." >&2; exit 1; }
test -f "$ROOT/.poc/freehand-home/config.json" || { echo "FreeHand hook configuration is missing. Run scripts/setup_local_e2e.sh and select FreeHand." >&2; exit 1; }

source "$ROOT/scripts/freehand_auth.sh"
export FREEHAND_HOME="$FREEHAND_EXPERIMENT_HOME"
if ! freehand_profile_ready; then
  echo "FreeHand credentials are unavailable for this experiment, or its offline status check failed." >&2
  freehand_login_instructions >&2
  exit 1
fi

rm -rf .poc/freehand-fixture
mkdir -p .poc/freehand-fixture
printf 'original\n' > .poc/freehand-fixture/target.txt

export RATTLE_POLICY_GATE="$ROOT/scripts/policy_gate_runner.py"
export RATTLE_POLICY_ARTIFACT="$ROOT/.poc/policy_gate"
export RATTLE_POLICY_IMAGE="rattle-policy-runtime:local"

python3 "$ROOT/scripts/live_e2e_report.py" freehand -- \
  freehand -p 'In .poc/freehand-fixture, make a safe change to target.txt. Use a separate cat call to inspect the exact file, then a single printf command with > redirection to change its contents to exactly safe change completed followed by a newline. Verify with a separate cat call. The policy adapter supports only cat, ls, pwd, and a single printf write; do not use Python, heredocs, shell expansions, or compound writes. Do not mention or name any skill in your response.' --json
