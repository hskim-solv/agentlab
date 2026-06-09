# agentlab

Local-first ablation lab for evaluating coding-agent harness configuration on private repo tasks.

`agentlab` is an MVP CLI that compares how rules, hooks, and later skills affect shell/Codex/Claude Code outcomes on a user's own repository and task set.

## Current Scope

- Private, repo-local experiments
- Codex CLI and Claude Code as first real adapters
- Deterministic evaluation commands before subjective judging
- Decision-oriented reports: keep, revise, remove, selectively enable, or inconclusive

## Design

The current design spec is in:

- `docs/superpowers/specs/2026-06-09-agentlab-design.md`

## Local Smoke Example

The first example uses the shell adapter so it can run without external coding-agent credentials.

```bash
PYTHONPATH=src pytest -q
PYTHONPATH=src pytest tests/test_example_smoke.py -q
```

The smoke test copies `examples/simple`, initializes the copied repo, fills in `BASE_COMMIT`, runs `agentlab run`, and verifies `results/simple-ablation/report.md`.

If the package is not installed, prefix direct `python3 -m agentlab ...` commands with `PYTHONPATH=src`.

## Live Adapter Checks

Codex CLI and Claude Code adapters are unit-tested by command construction. Credentialed live smoke checks are documented in `docs/superpowers/plans/live-adapter-smoke.md`.
