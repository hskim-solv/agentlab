from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from .adapters import get_adapter
from .features import materialize_features
from .hooks import run_hook_commands
from .models import Agent, Experiment, HarnessConfig, RunResult, Task
from .workspace import prepare_workspace


def run_experiment(experiment: Experiment, tasks: dict[str, Task], results_dir: str | Path) -> Path:
    results_path = Path(results_dir)
    results_path.mkdir(parents=True, exist_ok=True)
    runs_path = results_path / "runs.jsonl"

    with runs_path.open("w", encoding="utf-8") as runs_file:
        for task in tasks.values():
            for agent in experiment.agents:
                for config in experiment.configs.values():
                    for repeat_index in range(experiment.execution.repeats):
                        result = _run_one(experiment.id, task, agent, config, repeat_index, results_path)
                        runs_file.write(json.dumps(result.to_json_dict(), sort_keys=True) + "\n")

    return results_path


def _run_one(
    experiment_id: str,
    task: Task,
    agent: Agent,
    config: HarnessConfig,
    repeat_index: int,
    results_path: Path,
) -> RunResult:
    run_id = f"{experiment_id}-{task.id}-{agent.id}-{config.id}-{repeat_index}"
    workspace = prepare_workspace(task.repo, task.base_commit, results_path / "workspaces" / run_id)
    logs_dir = results_path / "logs" / run_id
    logs_dir.mkdir(parents=True, exist_ok=True)
    materialize_features(workspace, config)

    hook_events = []
    if config.hooks:
        hook_events.extend(run_hook_commands(config.hook_commands, workspace, logs_dir / "hooks-before"))

    adapter = get_adapter(agent.adapter)
    command = adapter.build_command(agent, task, config, workspace)
    started = time.monotonic()
    agent_result = subprocess.run(
        command,
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=task.timeout_sec,
    )
    latency_sec = time.monotonic() - started
    (logs_dir / "agent-stdout.log").write_text(agent_result.stdout, encoding="utf-8")
    (logs_dir / "agent-stderr.log").write_text(agent_result.stderr, encoding="utf-8")

    if config.hooks:
        hook_events.extend(run_hook_commands(config.hook_commands, workspace, logs_dir / "hooks-after"))

    eval_result = subprocess.run(
        ["bash", "-lc", task.eval_command],
        cwd=workspace,
        capture_output=True,
        text=True,
        timeout=task.timeout_sec,
    )
    (logs_dir / "eval-stdout.log").write_text(eval_result.stdout, encoding="utf-8")
    (logs_dir / "eval-stderr.log").write_text(eval_result.stderr, encoding="utf-8")

    diff_path = logs_dir / "diff.patch"
    diff = subprocess.run(["git", "diff", "--binary"], cwd=workspace, capture_output=True, text=True)
    diff_path.write_text(diff.stdout, encoding="utf-8")

    return RunResult(
        run_id=run_id,
        task_id=task.id,
        agent_id=agent.id,
        config_id=config.id,
        repeat_index=repeat_index,
        success=eval_result.returncode == 0,
        agent_exit_code=agent_result.returncode,
        eval_exit_code=eval_result.returncode,
        latency_sec=latency_sec,
        workspace=str(workspace),
        logs_dir=str(logs_dir),
        diff_path=str(diff_path),
        hook_events=hook_events,
    )
