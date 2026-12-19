#!/bin/sh
set -eu
if [ "$#" -ne 1 ] || { [ "$1" != "0" ] && [ "$1" != "1" ]; }; then
  echo "usage: policy_gate 0|1" >&2
  exit 2
fi
exec qemu-x86_64 -cpu max /policy_gate "$1"
