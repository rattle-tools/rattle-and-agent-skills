---
name: safe-code-change
description: Use when modifying repository files or implementing a code change. Inspect the relevant target first, make the smallest safe change, and verify the result.
allowed-tools: Read Write Edit Glob Grep
---

# Safe code change

1. Inspect the relevant target and repository state.
2. Make the smallest safe change.
3. Run the relevant checks after editing.
4. Report the actual result.

The Claude Code hook enforces the inspected-before-write rule. The formal Rattle policy also contains a test-success contract, but this POC does not yet connect that contract to a Claude success event.
