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
say "It will:"
say "  - check for Python 3, Docker Desktop/Engine, and FreeHand;"
say "  - ask before installing missing prerequisites;"
say "  - download the published verified policy_gate artifact;"
say "  - build a local Docker/QEMU runtime for the Linux artifact;"
say "  - create project-local FreeHand hook configuration under .poc/;"
say "  - run a deterministic E2E test in a disposable fixture repository."
say "No model request or API credential is used by the deterministic test."
printf 'Continue? [y/N] '
read -r answer
case "$answer" in [yY]|[yY][eE][sS]) ;; *) say "Cancelled."; exit 0 ;; esac

install_missing=""
if ! command -v python3 >/dev/null 2>&1; then install_missing="python3"; fi
if ! command -v docker >/dev/null 2>&1; then install_missing="${install_missing:+$install_missing, }Docker"; fi
if ! command -v freehand >/dev/null 2>&1; then install_missing="${install_missing:+$install_missing, }FreeHand"; fi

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

if [ "$OS" = "Darwin" ] && ! docker info >/dev/null 2>&1; then
  say "Docker Desktop is installed but not running; opening it."
  open -a Docker || true
fi
for _ in $(seq 1 60); do
  if docker info >/dev/null 2>&1; then break; fi
  sleep 2
done
docker info >/dev/null 2>&1 || fatal "Docker is not running. Start Docker Desktop and rerun."

if ! command -v freehand >/dev/null 2>&1; then
  say "Installing FreeHand from its official installer."
  tmp="$(mktemp)"
  trap 'rm -f "$tmp"' EXIT
  curl -LsSf https://raw.githubusercontent.com/microsoft/FreeHand/main/install.sh -o "$tmp"
  sh "$tmp"
  command -v freehand >/dev/null 2>&1 || fatal "FreeHand installation completed but the command is not on PATH."
fi

python3 scripts/download_policy_artifact.py

docker build --tag rattle-policy-runtime:local docker/policy-runtime

mkdir -p .poc/freehand-home .poc/fixture
cat > .poc/freehand-home/config.json <<EOF
{
  "hooks": {
    "pre_bash": [{"command": "python3 $ROOT/scripts/freehand_policy_hook.py", "timeout_s": 30}],
    "post_bash": [{"command": "python3 $ROOT/scripts/freehand_policy_hook.py", "timeout_s": 30}]
  }
}
EOF

RATTLE_POLICY_GATE="$ROOT/.poc/policy_gate" \
RATTLE_POLICY_IMAGE="rattle-policy-runtime:local" \
python3 scripts/run_local_e2e.py

say ""
say "Local E2E setup complete."
say "Deterministic test: python3 scripts/run_local_e2e.py"
say "FreeHand home: $ROOT/.poc/freehand-home"
say "To run a real model session, authenticate FreeHand locally and run:"
say "  FREEHAND_HOME=$ROOT/.poc/freehand-home freehand -p \"Make a safe change in the fixture repository.\""
say "The compiled policy is executed through Docker; the Rattle compiler is not required."
