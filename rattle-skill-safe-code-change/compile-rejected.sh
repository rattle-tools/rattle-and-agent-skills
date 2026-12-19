#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
IMAGE="ghcr.io/rattle-tools/rattle:0.1.0"

docker run --rm --platform linux/amd64 \
  -v "$(dirname "$ROOT")":/workspace \
  -w "/workspace/$(basename "$ROOT")" \
  "$IMAGE" bash -lc '
    set -euo pipefail
    printf "%s\n" "common --override_module=rattle=/opt/rattle/rattle" >> /root/.bazelrc
    if bazel build //rejected:rejected_policy 2>&1 | tee /tmp/rejected-policy.log; then
      echo "ERROR: rejected policy unexpectedly compiled" >&2
      exit 1
    fi
    if ! grep -Fq '`can_write` has goals' /tmp/rejected-policy.log; then
      echo "ERROR: the rejected-policy build failed, but not for the expected contract reason" >&2
      exit 1
    fi
    echo "Expected failure: Rattle rejected the unsafe policy contract"
  '
