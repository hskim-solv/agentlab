from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from pathlib import Path

from .adapters import get_adapter
from .features import materialize_features
from .hooks import run_hook_commands
from .models import COMMAND_NOT_RUN_EXIT_CODES, Agent, Experiment, HarnessConfig, RunResult, Task
from .workspace import prepare_workspace


class TaskValidationError(RuntimeError):
    pass


def run_experiment(experiment: Experiment, tasks: dict[str, Task], results_dir: str | Path) -> Path:
    results_path = Path(results_dir).resolve()
    results_path.mkdir(parents=True, exist_ok=True)
    runs_path = results_path / "runs.jsonl"
    workspace_root = _workspace_root(results_path)

    with runs_path.open("w", encoding="utf-8") as runs_file:
        for task in tasks.values():
            _validate_task_base(task, results_path, workspace_root)
            for agent in experiment.agents:
                for config in experiment.configs.values():
                    for repeat_index in range(experiment.execution.repeats):
                        result = _run_one(
                            experiment.id,
                            task,
                            agent,
                            config,
                            repeat_index,
                            results_path,
                            workspace_root,
                        )
                        runs_file.write(json.dumps(result.to_json_dict(), sort_keys=True) + "\n")

    return results_path


def _run_one(
    experiment_id: str,
    task: Task,
    agent: Agent,
    config: HarnessConfig,
    repeat_index: int,
    results_path: Path,
    workspace_root: Path,
) -> RunResult:
    run_id = f"{experiment_id}-{task.id}-{agent.id}-{config.id}-{repeat_index}"
    run_path_id = _path_id(run_id)
    workspace = prepare_workspace(task.repo, task.base_commit, workspace_root / run_path_id)
    logs_dir = results_path / "logs" / run_path_id
    logs_dir.mkdir(parents=True, exist_ok=True)
    _run_setup(task, workspace, logs_dir / "setup", timeout_sec=task.timeout_sec)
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

    acceptance_exit_code = None
    if task.acceptance_command:
        # Runs after the diff is captured so acceptance artifacts never leak into the recorded change.
        acceptance_result = subprocess.run(
            ["bash", "-lc", task.acceptance_command],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=task.timeout_sec,
        )
        (logs_dir / "acceptance-stdout.log").write_text(acceptance_result.stdout, encoding="utf-8")
        (logs_dir / "acceptance-stderr.log").write_text(acceptance_result.stderr, encoding="utf-8")
        acceptance_exit_code = acceptance_result.returncode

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
        acceptance_exit_code=acceptance_exit_code,
        requirement_met=(
            None if acceptance_exit_code is None or acceptance_exit_code in COMMAND_NOT_RUN_EXIT_CODES
            else acceptance_exit_code == 0
        ),
    )


def _validate_task_base(task: Task, results_path: Path, workspace_root: Path) -> None:
    logs_dir = results_path / "logs" / "_validation" / _path_id(task.id)
    logs_dir.mkdir(parents=True, exist_ok=True)
    workspace = prepare_workspace(
        task.repo,
        task.base_commit,
        workspace_root / "_validation" / _path_id(task.id),
    )
    _run_setup(task, workspace, logs_dir / "setup", timeout_sec=task.timeout_sec)
    result = _run_logged_shell(
        command=task.eval_command,
        workspace=workspace,
        logs_dir=logs_dir,
        stdout_name="base-eval-stdout.log",
        stderr_name="base-eval-stderr.log",
        timeout_sec=task.timeout_sec,
        task_id=task.id,
        description="base eval_command",
    )
    if result.returncode == 0:
        raise TaskValidationError(
            f"task {task.id!r} is invalid: eval_command already passes at base_commit {task.base_commit}"
        )
    if result.returncode in COMMAND_NOT_RUN_EXIT_CODES:
        raise TaskValidationError(
            f"task {task.id!r} is invalid: eval_command could not run at base_commit {task.base_commit} "
            f"(exit code {result.returncode})"
        )
    if task.acceptance_command:
        acceptance = _run_logged_shell(
            command=task.acceptance_command,
            workspace=workspace,
            logs_dir=logs_dir,
            stdout_name="base-acceptance-stdout.log",
            stderr_name="base-acceptance-stderr.log",
            timeout_sec=task.timeout_sec,
            task_id=task.id,
            description="base acceptance_command",
        )
        if acceptance.returncode == 0:
            raise TaskValidationError(
                f"task {task.id!r} is invalid: acceptance_command already passes at base_commit {task.base_commit}"
            )
        if acceptance.returncode in COMMAND_NOT_RUN_EXIT_CODES:
            raise TaskValidationError(
                f"task {task.id!r} is invalid: acceptance_command could not run at base_commit "
                f"{task.base_commit} (exit code {acceptance.returncode})"
            )


def _run_setup(task: Task, workspace: Path, logs_dir: Path, timeout_sec: int) -> None:
    if not task.setup_command:
        return
    result = _run_logged_shell(
        command=task.setup_command,
        workspace=workspace,
        logs_dir=logs_dir,
        stdout_name="stdout.log",
        stderr_name="stderr.log",
        timeout_sec=timeout_sec,
        task_id=task.id,
        description="setup_command",
    )
    if result.returncode != 0:
        raise TaskValidationError(f"task {task.id!r} setup_command failed with exit code {result.returncode}")


def _run_logged_shell(
    *,
    command: str,
    workspace: Path,
    logs_dir: Path,
    stdout_name: str,
    stderr_name: str,
    timeout_sec: int,
    task_id: str,
    description: str,
) -> subprocess.CompletedProcess[str]:
    logs_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = logs_dir / stdout_name
    stderr_path = logs_dir / stderr_name
    try:
        result = subprocess.run(
            ["bash", "-lc", command],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
    except subprocess.TimeoutExpired as exc:
        stdout_path.write_text(_output_text(exc.stdout), encoding="utf-8")
        stderr_path.write_text(_output_text(exc.stderr), encoding="utf-8")
        raise TaskValidationError(
            f"task {task_id!r} {description} timed out after {timeout_sec}s; logs: {logs_dir}"
        ) from exc
    except OSError as exc:
        stdout_path.write_text("", encoding="utf-8")
        stderr_path.write_text(str(exc), encoding="utf-8")
        raise TaskValidationError(f"task {task_id!r} {description} could not start; logs: {logs_dir}") from exc

    stdout_path.write_text(result.stdout, encoding="utf-8")
    stderr_path.write_text(result.stderr, encoding="utf-8")
    return result


def _output_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode(errors="replace")
    return value


def _workspace_root(results_path: Path) -> Path:
    return Path(tempfile.gettempdir()) / "agentlab-workspaces" / _path_id(str(results_path.resolve()))


def _path_id(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip(".-")
    return slug or "run"
