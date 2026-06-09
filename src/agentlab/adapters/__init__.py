from __future__ import annotations

from .claude_code import ClaudeCodeAdapter
from .codex_cli import CodexCliAdapter
from .shell import ShellAdapter


def get_adapter(name: str):
    adapters = {
        "shell": ShellAdapter(),
        "codex_cli": CodexCliAdapter(),
        "claude_code": ClaudeCodeAdapter(),
    }
    if name not in adapters:
        raise ValueError(f"unknown adapter: {name}")
    return adapters[name]
