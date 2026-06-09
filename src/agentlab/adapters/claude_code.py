from __future__ import annotations

from pathlib import Path

from agentlab.models import Agent, HarnessConfig, Task


class ClaudeCodeAdapter:
    name = "claude_code"

    def build_prompt(self, task: Task, config: HarnessConfig) -> str:
        return task.instruction

    def build_command(
        self,
        agent: Agent,
        task: Task,
        config: HarnessConfig,
        workspace: Path,
    ) -> list[str]:
        command = [
            "claude",
            "--print",
            "--output-format",
            "json",
            "--no-session-persistence",
            "--permission-mode",
            "dontAsk",
        ]
        if agent.model:
            command.extend(["--model", agent.model])
        command.append(self.build_prompt(task, config))
        return command
