# Live Adapter Smoke Commands

These commands validate only local CLI availability and command construction. They are not part of the default test suite because they may require credentials and network access.

## Codex CLI

```bash
codex --version
codex exec --help | sed -n '1,80p'
```

Expected:

```text
codex-cli 0.138.0 or newer
Run Codex non-interactively
```

## Claude Code

```bash
claude --version
claude --help | sed -n '1,80p'
```

Expected:

```text
Claude Code
Claude Code - starts an interactive session by default, use -p/--print for non-interactive output
```
