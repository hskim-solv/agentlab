import json
import subprocess
from pathlib import Path

import pytest

from agentlab.cli import main
from agentlab.models import Agent, ExecutionConfig, Experiment, HarnessConfig, Task
from agentlab.runner import TaskValidationError, run_experiment


def make_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=path, check=True, capture_output=True, text=True)
    subprocess.run(
        ["git", "config", "user.email", "agentlab@example.test"],
        cwd=path,
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Agent Lab"],
        cwd=path,
        check=True,
        capture_output=True,
        text=True,
    )
    (path / "solve.sh").write_text("printf changed > app.txt\n", encoding="utf-8")
    (path / "app.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=path, check=True, capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=path, check=True, capture_output=True, text=True)


def test_run_experiment_writes_runs_jsonl(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    task_dir = tmp_path / "tasks" / "change-file"
    task_dir.mkdir(parents=True)
    task = Task(
        id="change-file",
        repo=str(repo),
        base_commit=commit,
        instruction="Change app.txt.",
        eval_command="grep changed app.txt",
        timeout_sec=60,
    )
    experiment = Experiment(
        id="exp",
        agents=[Agent(id="shell", adapter="shell", command="bash solve.sh")],
        tasks=[str(task_dir)],
        configs={"baseline": HarnessConfig(id="baseline")},
        execution=ExecutionConfig(repeats=1, timeout_sec=60),
    )

    results_dir = run_experiment(experiment, {"change-file": task}, tmp_path / "results")

    runs = [json.loads(line) for line in (results_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(runs) == 1
    assert runs[0]["success"] is True
    assert Path(runs[0]["logs_dir"]).is_absolute()
    assert Path(runs[0]["diff_path"]).exists()


def test_run_experiment_rejects_task_when_base_already_passes(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    task = Task(
        id="already-passing",
        repo=str(repo),
        base_commit=commit,
        instruction="No-op.",
        eval_command="grep base app.txt",
        timeout_sec=60,
    )
    agent_marker = tmp_path / "agent-ran"
    experiment = Experiment(
        id="exp",
        agents=[Agent(id="shell", adapter="shell", command=f"printf ran > {agent_marker}")],
        tasks=[],
        configs={"baseline": HarnessConfig(id="baseline")},
        execution=ExecutionConfig(repeats=1, timeout_sec=60),
    )

    with pytest.raises(TaskValidationError, match="already passes"):
        run_experiment(experiment, {"already-passing": task}, tmp_path / "results")

    assert not (tmp_path / "results" / "runs.jsonl").read_text(encoding="utf-8")
    assert not agent_marker.exists()


def test_run_experiment_rejects_task_when_base_eval_cannot_run(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    agent_marker = tmp_path / "agent-ran"
    task = Task(
        id="missing-eval",
        repo=str(repo),
        base_commit=commit,
        instruction="Change app.txt.",
        eval_command="definitely-not-an-agentlab-command",
        timeout_sec=60,
    )
    experiment = Experiment(
        id="exp",
        agents=[Agent(id="shell", adapter="shell", command=f"printf ran > {agent_marker}")],
        tasks=[],
        configs={"baseline": HarnessConfig(id="baseline")},
        execution=ExecutionConfig(repeats=1, timeout_sec=60),
    )

    with pytest.raises(TaskValidationError, match="could not run"):
        run_experiment(experiment, {"missing-eval": task}, tmp_path / "results")

    assert not (tmp_path / "results" / "runs.jsonl").read_text(encoding="utf-8")
    assert not agent_marker.exists()


def test_run_experiment_rejects_task_when_setup_fails(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    task = Task(
        id="broken-setup",
        repo=str(repo),
        base_commit=commit,
        instruction="Change app.txt.",
        eval_command="grep changed app.txt",
        setup_command="printf setup-failed >&2; exit 9",
        timeout_sec=60,
    )
    experiment = Experiment(
        id="exp",
        agents=[Agent(id="shell", adapter="shell", command="bash solve.sh")],
        tasks=[],
        configs={"baseline": HarnessConfig(id="baseline")},
        execution=ExecutionConfig(repeats=1, timeout_sec=60),
    )

    with pytest.raises(TaskValidationError, match="setup_command failed"):
        run_experiment(experiment, {"broken-setup": task}, tmp_path / "results")

    stderr_log = tmp_path / "results" / "logs" / "_validation" / "broken-setup" / "setup" / "stderr.log"
    assert stderr_log.read_text(encoding="utf-8") == "setup-failed"


def test_run_experiment_runs_setup_before_agent_and_eval(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    (repo / "solve.sh").write_text("test -f setup.txt && printf changed > app.txt\n", encoding="utf-8")
    subprocess.run(["git", "add", "solve.sh"], cwd=repo, check=True, capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", "require setup"], cwd=repo, check=True, capture_output=True, text=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
    task = Task(
        id="setup-before-agent",
        repo=str(repo),
        base_commit=commit,
        instruction="Change app.txt.",
        eval_command="grep changed app.txt",
        setup_command="printf ready > setup.txt",
        timeout_sec=60,
    )
    experiment = Experiment(
        id="exp",
        agents=[Agent(id="shell", adapter="shell", command="bash solve.sh")],
        tasks=[],
        configs={"baseline": HarnessConfig(id="baseline")},
        execution=ExecutionConfig(repeats=1, timeout_sec=60),
    )

    results_dir = run_experiment(experiment, {"setup-before-agent": task}, tmp_path / "results")

    runs = [json.loads(line) for line in (results_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    assert runs[0]["success"] is True
    assert Path(runs[0]["workspace"], "setup.txt").read_text(encoding="utf-8") == "ready"


def test_cli_run_loads_experiment_and_tasks(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()

    task_dir = tmp_path / "tasks" / "change-file"
    task_dir.mkdir(parents=True)
    (task_dir / "task.yaml").write_text(
        "\n".join(
            [
                "id: change-file",
                f"repo: {repo}",
                f"base_commit: {commit}",
                "instruction: Change app.txt.",
                "eval_command: grep changed app.txt",
                "timeout_sec: 60",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    experiment_path = tmp_path / "experiment.yaml"
    experiment_path.write_text(
        "\n".join(
            [
                "experiment:",
                "  id: exp",
                "agents:",
                "  - id: shell",
                "    adapter: shell",
                "    command: bash solve.sh",
                "tasks:",
                "  include:",
                f"    - {task_dir}",
                "configs:",
                "  baseline: {}",
                "execution:",
                "  repeats: 1",
                "  timeout_sec: 60",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    assert main(["run", str(experiment_path)]) == 0

    runs_path = tmp_path / "results" / "exp" / "runs.jsonl"
    runs = [json.loads(line) for line in runs_path.read_text(encoding="utf-8").splitlines()]
    assert len(runs) == 1
    assert runs[0]["success"] is True
