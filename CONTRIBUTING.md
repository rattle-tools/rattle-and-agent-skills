# Contributing

Thank you for improving this experiment.

## Before opening a pull request

1. Run `bash scripts/setup_poc.sh`.
2. Run the local Claude experiment if the hook or skill changes.
3. Run the Rattle workflow or `bazel build //verified:policy_gate` on Linux x86-64.
4. Confirm that the intentionally unsafe policy is still rejected.
5. Keep documentation explicit about what is formally proved and what is only demonstrated by the adapter.

## Pull requests

Use a focused branch and explain the behavior change. Include the relevant command output or GitHub Actions run. Do not commit credentials, generated Bazel output, Claude transcripts containing sensitive data, or downloaded artifacts.

## Scope

This is a research proof of concept. New adapters should add an integration test that exercises the real tool event path, not only a direct policy unit test.
