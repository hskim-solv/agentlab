# agentlab

Local-first ablation lab for evaluating coding-agent harness configuration on private repo tasks.

`agentlab` is currently in design review. The intended MVP is a CLI that compares how rules, hooks, and later skills affect Codex CLI and Claude Code outcomes on a user's own repository and task set.

## Current Scope

- Private, repo-local experiments
- Codex CLI and Claude Code as first real adapters
- Deterministic evaluation commands before subjective judging
- Decision-oriented reports: keep, revise, remove, selectively enable, or inconclusive

## Design

The current design spec is in:

- `docs/superpowers/specs/2026-06-09-agentlab-design.md`

No implementation code has been added yet.
