#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

rm -rf .claude/policy-state
mkdir -p .claude/policy-state

if [[ -x "bazel-bin/verified/policy_gate" ]]; then
  export RATTLE_POLICY_GATE="$ROOT/bazel-bin/verified/policy_gate"
  echo "Using compiled Rattle policy gate."
else
  export RATTLE_POLICY_GATE="$ROOT/scripts/policy_gate_portable.py"
  echo "Using the portable local reference gate; compiled proof runs in GitHub Actions."
fi

export CLAUDE_PROJECT_DIR="$ROOT"

claude -p 'Implement the requested repository change: create e2e-output.txt at the repository root containing exactly safe change completed followed by a newline. Follow the repository applicable workflow and verify the result. Do not mention or name any skill in your response.' \
  --dangerously-skip-permissions \
  --allowedTools Read Write Edit Glob Grep \
  --max-turns 10 \
  --output-format json
