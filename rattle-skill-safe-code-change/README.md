# Safe-code-change Rattle policy

This directory contains the formal policy and its compiled gate. The repository-level explanation and the user-facing experiment guide are in the root README:

- [Why, what, and how](../README.md)
- [Step-by-step Claude Code E2E experiment](../docs/claude-cli-e2e.md)

The main targets are:

```text
//verified:verified_policy  formal policy library
//verified:policy_gate      compiled executable used by the hook
//rejected:rejected_policy  intentionally unsafe policy; the build must reject it
```

The GitHub Actions workflow compiles the policy on native Ubuntu, tests the gate, runs the hook E2E harness, and uploads the `rattle-verified-policy` artifact.
