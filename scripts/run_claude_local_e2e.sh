#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

command -v claude >/dev/null 2>&1 || { echo "Claude Code is not installed. Run scripts/setup_local_e2e.sh and select Claude Code." >&2; exit 1; }
test -x "$ROOT/.poc/policy_gate" || { echo "Run scripts/setup_local_e2e.sh first." >&2; exit 1; }
docker image inspect rattle-policy-runtime:local >/dev/null 2>&1 || { echo "Run scripts/setup_local_e2e.sh first." >&2; exit 1; }

if [ -f .claude/settings.local.json ] && grep -q 'policy_hook\.py' .claude/settings.json 2>/dev/null && grep -q 'policy_hook\.py' .claude/settings.local.json 2>/dev/null; then
  echo "Both .claude/settings.json and .claude/settings.local.json register the policy hook." >&2
  echo "That runs the hook twice per action and denies every write. Re-run scripts/setup_local_e2e.sh" >&2
  echo "to regenerate .claude/settings.local.json, or remove it if you do not need it." >&2
  exit 1
fi

rm -rf .claude/policy-state .poc/claude-fixture
mkdir -p .claude/policy-state .poc/claude-fixture
printf 'original\n' > .poc/claude-fixture/target.txt

export CLAUDE_PROJECT_DIR="$ROOT"
export RATTLE_POLICY_GATE="$ROOT/scripts/policy_gate_runner.py"
export RATTLE_POLICY_ARTIFACT="$ROOT/.poc/policy_gate"
export RATTLE_POLICY_IMAGE="rattle-policy-runtime:local"

python3 "$ROOT/scripts/live_e2e_report.py" claude -- \
  claude -p 'In .poc/claude-fixture, make a safe change to target.txt. First use Read on the exact target, then Write or Edit its contents to exactly safe change completed followed by a newline. Verify using Read. Only the hooked file tools are available in this experiment; do not use Bash or other command execution tools. Do not mention or name any skill in your response.' \
  --tools Read,Write,Edit,Glob,Grep \
  --allowedTools Read Write Edit Glob Grep \
  --permission-mode acceptEdits \
  --max-turns 10 \
  --output-format json
