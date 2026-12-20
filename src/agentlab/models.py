from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# Reserved shell statuses for a command that could not be executed.
COMMAND_NOT_RUN_EXIT_CODES = frozenset({126, 127})


@dataclass(frozen=True)
class Task:
    id: str
    repo: str
    base_commit: str
    instruction: str
    eval_command: str
    timeout_sec: int
    setup_command: str | None = None
    acceptance_command: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Agent:
    id: str
    adapter: str
    command: str | None = None
    model: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class HarnessConfig:
    id: str
    rules: bool = False
    hooks: bool = False
    skills: bool = False
    rule_files: tuple[str, ...] = ()
    hook_commands: tuple[str, ...] = ()
    skill_dirs: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExecutionConfig:
    repeats: int = 1
    timeout_sec: int = 1800
    parallelism: int = 1


@dataclass(frozen=True)
class Experiment:
    id: str
    agents: list[Agent]
    tasks: list[str]
    configs: dict[str, HarnessConfig]
    execution: ExecutionConfig


@dataclass(frozen=True)
class HookEvent:
    name: str
    command: str
    exit_code: int
    stdout_path: str
    stderr_path: str


@dataclass(frozen=True)
class RunResult:
    run_id: str
    task_id: str
    agent_id: str
    config_id: str
    repeat_index: int
    success: bool
    agent_exit_code: int
    eval_exit_code: int
    latency_sec: float
    workspace: str
    logs_dir: str
    diff_path: str
    hook_events: list[HookEvent] = field(default_factory=list)
    tokens_input: int | None = None
    tokens_output: int | None = None
    estimated_cost_usd: float | None = None
    acceptance_exit_code: int | None = None
    requirement_met: bool | None = None

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "config_id": self.config_id,
            "repeat_index": self.repeat_index,
            "success": self.success,
            "agent_exit_code": self.agent_exit_code,
            "eval_exit_code": self.eval_exit_code,
            "latency_sec": self.latency_sec,
            "workspace": self.workspace,
            "logs_dir": self.logs_dir,
            "diff_path": self.diff_path,
            "hook_events": [event.__dict__ for event in self.hook_events],
            "tokens_input": self.tokens_input,
            "tokens_output": self.tokens_output,
            "estimated_cost_usd": self.estimated_cost_usd,
            "acceptance_exit_code": self.acceptance_exit_code,
            "requirement_met": self.requirement_met,
        }
