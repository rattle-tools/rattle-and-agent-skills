#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

command -v claude >/dev/null 2>&1 || { echo "Claude Code is not installed. Run scripts/setup_local_e2e.sh and select Claude Code." >&2; exit 1; }
test -x "$ROOT/.poc/policy_gate" || { echo "Run scripts/setup_local_e2e.sh first." >&2; exit 1; }
docker image inspect rattle-policy-runtime:local >/dev/null 2>&1 || { echo "Run scripts/setup_local_e2e.sh first." >&2; exit 1; }

rm -rf .claude/policy-state .poc/claude-fixture
mkdir -p .claude/policy-state .poc/claude-fixture
printf 'original\n' > .poc/claude-fixture/target.txt

export CLAUDE_PROJECT_DIR="$ROOT"
export RATTLE_POLICY_GATE="$ROOT/scripts/policy_gate_runner.py"
export RATTLE_POLICY_ARTIFACT="$ROOT/.poc/policy_gate"
export RATTLE_POLICY_IMAGE="rattle-policy-runtime:local"

claude -p 'In .poc/claude-fixture, make a safe change to target.txt. First inspect the target, then change its contents to exactly safe change completed followed by a newline. Verify the result. Do not mention or name any skill in your response.' \
  --allowedTools Read Write Edit Glob Grep Bash \
  --max-turns 10 \
  --output-format json
