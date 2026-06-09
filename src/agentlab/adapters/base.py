from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from agentlab.models import Agent, HarnessConfig, Task


@dataclass(frozen=True)
class AdapterRun:
    command: list[str]
    prompt: str
    cwd: Path
    timeout_sec: int


class AgentAdapter(Protocol):
    name: str

    def build_prompt(self, task: Task, config: HarnessConfig) -> str:
        ...

    def build_command(
        self,
        agent: Agent,
        task: Task,
        config: HarnessConfig,
        workspace: Path,
    ) -> list[str]:
        ...
