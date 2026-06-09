from pathlib import Path

import pytest

from agentlab.adapters import get_adapter
from agentlab.adapters.claude_code import ClaudeCodeAdapter
from agentlab.adapters.codex_cli import CodexCliAdapter
from agentlab.adapters.shell import ShellAdapter
from agentlab.models import Agent, HarnessConfig, Task


def sample_task() -> Task:
    return Task(
        id="task-1",
        repo=".",
        base_commit="HEAD",
        instruction="Fix the issue.",
        eval_command="pytest",
        timeout_sec=300,
    )


def test_shell_adapter_uses_configured_command(tmp_path: Path):
    adapter = ShellAdapter()
    command = adapter.build_command(
        Agent(id="shell", adapter="shell", command="bash solve.sh"),
        sample_task(),
        HarnessConfig(id="baseline"),
        tmp_path,
    )

    assert command == ["bash", "-lc", "bash solve.sh"]


def test_shell_adapter_rejects_missing_command(tmp_path: Path):
    adapter = ShellAdapter()

    with pytest.raises(ValueError, match="agent.command"):
        adapter.build_command(
            Agent(id="shell", adapter="shell"),
            sample_task(),
            HarnessConfig(id="baseline"),
            tmp_path,
        )


def test_codex_adapter_uses_exec_workspace_write_ephemeral_json(tmp_path: Path):
    adapter = CodexCliAdapter()
    command = adapter.build_command(
        Agent(id="codex", adapter="codex_cli"),
        sample_task(),
        HarnessConfig(id="baseline"),
        tmp_path,
    )

    assert command == [
        "codex",
        "exec",
        "--cd",
        str(tmp_path),
        "--sandbox",
        "workspace-write",
        "--ephemeral",
        "--json",
        "Fix the issue.",
    ]
    assert "--ask-for-approval" not in command


def test_codex_adapter_includes_optional_model(tmp_path: Path):
    adapter = CodexCliAdapter()
    command = adapter.build_command(
        Agent(id="codex", adapter="codex_cli", model="gpt-5.5"),
        sample_task(),
        HarnessConfig(id="baseline"),
        tmp_path,
    )

    assert command[-3:] == ["--model", "gpt-5.5", "Fix the issue."]


def test_claude_adapter_uses_print_json_no_session_and_dont_ask(tmp_path: Path):
    adapter = ClaudeCodeAdapter()
    command = adapter.build_command(
        Agent(id="claude", adapter="claude_code"),
        sample_task(),
        HarnessConfig(id="baseline"),
        tmp_path,
    )

    assert command == [
        "claude",
        "--print",
        "--output-format",
        "json",
        "--no-session-persistence",
        "--permission-mode",
        "dontAsk",
        "Fix the issue.",
    ]


def test_claude_adapter_includes_optional_model(tmp_path: Path):
    adapter = ClaudeCodeAdapter()
    command = adapter.build_command(
        Agent(id="claude", adapter="claude_code", model="sonnet"),
        sample_task(),
        HarnessConfig(id="baseline"),
        tmp_path,
    )

    assert command[-3:] == ["--model", "sonnet", "Fix the issue."]


def test_get_adapter_returns_known_adapters():
    assert isinstance(get_adapter("shell"), ShellAdapter)
    assert isinstance(get_adapter("codex_cli"), CodexCliAdapter)
    assert isinstance(get_adapter("claude_code"), ClaudeCodeAdapter)


def test_get_adapter_rejects_unknown_name():
    with pytest.raises(ValueError, match="unknown adapter: nope"):
        get_adapter("nope")
