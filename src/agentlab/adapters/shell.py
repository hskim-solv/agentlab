from __future__ import annotations

from pathlib import Path

from agentlab.models import Agent, HarnessConfig, Task


class ShellAdapter:
    name = "shell"

    def build_prompt(self, task: Task, config: HarnessConfig) -> str:
        return task.instruction

    def build_command(
        self,
        agent: Agent,
        task: Task,
        config: HarnessConfig,
        workspace: Path,
    ) -> list[str]:
        if not agent.command:
            raise ValueError("shell adapter requires agent.command")
        return ["bash", "-lc", agent.command]
