# Safety: what this installer does, and what we actually tested

We can't guarantee this is safe on every machine — no project honestly can.
What we can do is tell you exactly what the installer does, show you how to
read it before running it, and point you at public proof that it ran clean on
a fresh machine, not just our own.

## Read before you run

This is not a `curl | bash` installer. You clone the repository first, so the
script sits on your disk before you run it:

```sh
git clone https://github.com/rattle-tools/rattle-and-agent-skills.git
cd rattle-and-agent-skills
cat scripts/setup_local_e2e.sh   # read it yourself before running it
bash scripts/setup_local_e2e.sh
```

The installer also asks for confirmation before it changes anything on your
machine (see `Continue? [y/N]` in the script), and again before installing any
missing prerequisite.

## What the installer does

- Checks for Python 3, Docker, and your chosen agent CLI (Claude Code or
  Microsoft FreeHand).
- Asks before installing anything missing, using your OS's normal package
  manager (Homebrew, apt, dnf, or winget) — never a custom installer of ours.
- Downloads one file: the published `policy_gate` binary, from a pinned
  GitHub Release URL, and verifies it against a pinned SHA-256 checksum
  before using it. If the checksum doesn't match, the file is deleted and
  the installer stops. See `scripts/download_policy_artifact.py`.
- Builds a small local Docker image (`rattle-policy-runtime:local`) containing
  only Alpine Linux and `qemu-x86_64`, so the published Linux binary can run
  on macOS and Windows too.
- Writes hook configuration inside this project only (`.claude/settings.local.json`
  or `.poc/freehand-home/config.json`), never to your global shell profile or
  global agent configuration.
- Runs a deterministic test against a disposable fixture directory it creates
  itself (`.poc/fixture/`), not your real files.

## What it does not do

- It does not read, copy, or upload your FreeHand or Claude Code credentials.
  Authentication happens through each tool's own official login flow, on your
  machine, and stays there.
- It does not modify files outside this project directory, beyond installing
  the prerequisites you explicitly approved.
- It does not call a model or use network access for the deterministic test —
  that test uses no account and no API key.
- It does not require root or sudo for anything except the one prerequisite
  install step you already approved (and only if your package manager needs
  it).

## What we actually tested, and where you can see it

Claims are easy to make. Here is what runs automatically, on GitHub-hosted
runners — not our own machines — every time this project changes, with public
logs you can open yourself:

- **[Rattle skill policy proof](https://github.com/rattle-tools/rattle-and-agent-skills/actions/workflows/rattle-skill-proof.yml)**
  compiles the real policy with Rattle, proves it, confirms the intentionally
  unsafe version is rejected at compile time, and smoke-tests the compiled
  binary's allow/deny output — on a fresh Ubuntu runner, from scratch, every
  run.
- **[Local setup regression tests](https://github.com/rattle-tools/rattle-and-agent-skills/actions/workflows/local-setup-tests.yml)**
  exercises the setup and login flow itself, on both a fresh Ubuntu and a
  fresh macOS runner, using isolated test fixtures.

Open either link, pick a recent green run, and read the raw log output. That
is the same evidence we rely on ourselves — not a summary we wrote about it.

## What this does not prove

A clean CI run on a GitHub-hosted runner is strong evidence the installer
works as described on a known, fresh configuration. It is not a guarantee
about your specific machine, your existing Docker setup, or software already
installed. If your environment is unusual, read the script first — it is
short, plain bash, and does nothing it does not say it does.
