#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

command -v python3 >/dev/null || { echo "Python 3 is required." >&2; exit 1; }

if ! command -v claude >/dev/null; then
  command -v npm >/dev/null || { echo "npm is required to install Claude Code." >&2; exit 1; }
  echo "Installing Claude Code..."
  npm install --global @anthropic-ai/claude-code
fi

mkdir -p .claude/policy-state .poc
printf 'portable reference gate\n' > .poc/README
chmod +x scripts/run_claude_poc.sh

cat <<'EOF'
Setup complete.

Start the Claude experiment with:
  ./scripts/run_claude_poc.sh

The compiled Rattle gate is verified on the native Ubuntu GitHub Actions runner.
EOF
