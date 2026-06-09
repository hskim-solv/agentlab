from __future__ import annotations

import subprocess
from pathlib import Path

from .models import HookEvent


def run_hook_commands(
    commands: list[str] | tuple[str, ...],
    cwd: str | Path,
    logs_dir: str | Path,
) -> list[HookEvent]:
    cwd_path = Path(cwd).resolve()
    logs_path = Path(logs_dir).resolve()
    logs_path.mkdir(parents=True, exist_ok=True)
    events: list[HookEvent] = []

    for index, command in enumerate(commands):
        result = subprocess.run(
            ["bash", "-lc", command],
            cwd=cwd_path,
            capture_output=True,
            text=True,
        )
        stdout_path = logs_path / f"hook-{index}-stdout.log"
        stderr_path = logs_path / f"hook-{index}-stderr.log"
        stdout_path.write_text(result.stdout, encoding="utf-8")
        stderr_path.write_text(result.stderr, encoding="utf-8")
        events.append(
            HookEvent(
                name=f"hook-{index}",
                command=command,
                exit_code=result.returncode,
                stdout_path=str(stdout_path),
                stderr_path=str(stderr_path),
            )
        )

    return events
