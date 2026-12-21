#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

say() { printf '%s\n' "$*"; }
fatal() { say "ERROR: $*" >&2; exit 1; }

OS="$(uname -s)"
ARCH="$(uname -m)"
if [ "$OS" = "Darwin" ]; then
  PLATFORM="macOS"
elif [ "$OS" = "Linux" ]; then
  PLATFORM="Linux"
else
  fatal "This shell installer supports macOS and Linux. On Windows, run scripts/setup_local_e2e.ps1 in PowerShell."
fi

say "This installer will prepare the local Rattle Agent Skill E2E on $PLATFORM ($ARCH)."
say "The compiled Rattle policy will run inside Docker/QEMU; Rattle itself is not installed."
say "Select the local agent runtime:"
say "  1) Claude Code"
say "  2) Microsoft FreeHand"
printf 'Runtime [1/2]: '
read -r runtime_choice
case "$runtime_choice" in
  1) RUNTIME="claude"; RUNTIME_NAME="Claude Code" ;;
  2) RUNTIME="freehand"; RUNTIME_NAME="Microsoft FreeHand" ;;
  *) say "Cancelled."; exit 0 ;;
esac

say "The installer will:"
say "  - check for Python 3, Docker, and $RUNTIME_NAME;"
say "  - ask before installing missing prerequisites;"
say "  - download the published verified policy_gate release asset;"
say "  - build the local Docker/QEMU runtime;"
say "  - configure the $RUNTIME_NAME hook in this project;"
say "  - run a deterministic E2E test in a disposable fixture repository."
say "No model request or API credential is used by the deterministic test."
printf 'Continue? [y/N] '
read -r answer
case "$answer" in [yY]|[yY][eE][sS]) ;; *) say "Cancelled."; exit 0 ;; esac

install_missing=""
if ! command -v python3 >/dev/null 2>&1; then install_missing="python3"; fi
if ! command -v docker >/dev/null 2>&1; then install_missing="${install_missing:+$install_missing, }Docker"; fi
if [ "$RUNTIME" = "claude" ]; then
  command -v npm >/dev/null 2>&1 || install_missing="${install_missing:+$install_missing, }npm"
  command -v claude >/dev/null 2>&1 || install_missing="${install_missing:+$install_missing, }Claude Code"
else
  command -v freehand >/dev/null 2>&1 || install_missing="${install_missing:+$install_missing, }FreeHand"
fi

if [ -n "$install_missing" ]; then
  say "Missing prerequisites: $install_missing"
  printf 'Install missing prerequisites now? [y/N] '
  read -r answer
  case "$answer" in [yY]|[yY][eE][sS]) ;; *) fatal "Prerequisites are required. Re-run and accept installation, or install them manually." ;; esac
fi

if ! command -v brew >/dev/null 2>&1 && [ "$OS" = "Darwin" ] && [ -n "$install_missing" ]; then
  fatal "Homebrew is required to install missing macOS prerequisites. Install it from https://brew.sh and rerun."
fi

if ! command -v python3 >/dev/null 2>&1; then
  if [ "$OS" = "Darwin" ]; then brew install python
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get update && sudo apt-get install -y python3
  elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y python3
  else fatal "Install Python 3.10+ and rerun."; fi
fi

if ! command -v docker >/dev/null 2>&1; then
  if [ "$OS" = "Darwin" ]; then brew install --cask docker
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get update && sudo apt-get install -y docker.io
  elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y moby-engine
  else fatal "Install Docker Engine and rerun."; fi
fi

if [ "$RUNTIME" = "claude" ] && ! command -v npm >/dev/null 2>&1; then
  if [ "$OS" = "Darwin" ]; then brew install node
  elif command -v apt-get >/dev/null 2>&1; then sudo apt-get update && sudo apt-get install -y npm
  else fatal "Install Node.js/npm and rerun."; fi
fi

if [ "$OS" = "Darwin" ] && ! docker info >/dev/null 2>&1; then
  say "Docker Desktop is installed but not running; opening it."
  open -a Docker || true
fi
for _ in $(seq 1 60); do
  if docker info >/dev/null 2>&1; then break; fi
  sleep 2
done
docker info >/dev/null 2>&1 || fatal "Docker is not running. Start Docker Desktop and rerun."

if [ "$RUNTIME" = "claude" ] && ! command -v claude >/dev/null 2>&1; then
  say "Installing Claude Code from npm."
  npm install --global @anthropic-ai/claude-code
  command -v claude >/dev/null 2>&1 || fatal "Claude Code installation completed but the command is not on PATH."
fi

if [ "$RUNTIME" = "freehand" ] && ! command -v freehand >/dev/null 2>&1; then
  say "Installing FreeHand from its official installer."
  tmp="$(mktemp)"
  trap 'rm -f "$tmp"' EXIT
  curl -LsSf https://raw.githubusercontent.com/microsoft/FreeHand/main/install.sh -o "$tmp"
  sh "$tmp"
  command -v freehand >/dev/null 2>&1 || fatal "FreeHand installation completed but the command is not on PATH."
fi

python3 scripts/download_policy_artifact.py
docker build --tag rattle-policy-runtime:local docker/policy-runtime
mkdir -p .poc/freehand-home .poc/fixture .claude/policy-state

if [ "$RUNTIME" = "claude" ]; then
  if grep -q 'policy_hook\.py' .claude/settings.json 2>/dev/null; then
    say "The committed .claude/settings.json already registers the policy hook."
    say "Skipping .claude/settings.local.json to avoid running the hook twice per action,"
    say "which would deny every write right after allowing it."
  else
    if [ -f .claude/settings.local.json ]; then
      cp .claude/settings.local.json ".claude/settings.local.json.backup.$(date +%Y%m%d%H%M%S)"
      say "Backed up existing .claude/settings.local.json before updating the hook."
    fi
    cat > .claude/settings.local.json <<EOF
{
  "hooks": {
    "PreToolUse": [{"matcher": "Write|Edit|NotebookEdit", "hooks": [{"type": "command", "command": "python3 $ROOT/.claude/hooks/policy_hook.py"}]}],
    "PostToolUse": [{"matcher": "Read|Glob|Grep|Write|Edit|NotebookEdit", "hooks": [{"type": "command", "command": "python3 $ROOT/.claude/hooks/policy_hook.py"}] }]
  }
}
EOF
  fi
fi

if [ "$RUNTIME" = "freehand" ]; then
  # Preserve provider/model settings selected by an earlier FreeHand login.
  python3 - "$ROOT" <<'PY'
import json
from pathlib import Path
import shlex
import sys

root = Path(sys.argv[1])
path = root / '.poc/freehand-home/config.json'
config = json.loads(path.read_text()) if path.exists() else {}
hooks = config.setdefault('hooks', {})
command = shlex.join(['python3', str(root / 'scripts/freehand_policy_hook.py')])
for event in ('pre_bash', 'post_bash'):
    hooks[event] = [{'command': command, 'timeout_s': 30}]
path.write_text(json.dumps(config, indent=2) + '\n')
PY
fi

RATTLE_POLICY_GATE="$ROOT/.poc/policy_gate" \
RATTLE_POLICY_IMAGE="rattle-policy-runtime:local" \
python3 scripts/run_local_e2e.py

say ""
say "Local E2E setup complete for $RUNTIME_NAME."
say "Deterministic test: python3 scripts/run_local_e2e.py"
if [ "$RUNTIME" = "claude" ]; then
  say "Authenticate Claude Code, then run:"
  say "  ./scripts/run_claude_local_e2e.sh"
else
  source "$ROOT/scripts/freehand_auth.sh"
  setup_freehand_login
  say "Run the live FreeHand example after signing in:"
  say "  ./scripts/run_freehand_local_e2e.sh"
fi
say "The compiled policy is executed through Docker; the Rattle compiler is not required."
