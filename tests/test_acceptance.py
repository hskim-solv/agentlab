import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from agentlab.config import load_task
from agentlab.models import Agent, ExecutionConfig, Experiment, HarnessConfig, Task
from agentlab.report import write_report
from agentlab.runner import TaskValidationError, run_experiment


def _git_repo(path: Path, files: dict[str, str]) -> str:
    path.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (path / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    subprocess.run(
        ["git", "-c", "user.email=a@example.test", "-c", "user.name=lab", "add", "."], cwd=path, check=True
    )
    subprocess.run(
        ["git", "-c", "user.email=a@example.test", "-c", "user.name=lab", "commit", "-qm", "base"],
        cwd=path,
        check=True,
    )
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=path, text=True).strip()


def _experiment(agents: list[Agent], repeats: int = 1) -> Experiment:
    return Experiment(
        id="exp",
        agents=agents,
        tasks=[],
        configs={"baseline": HarnessConfig(id="baseline")},
        execution=ExecutionConfig(repeats=repeats, timeout_sec=60),
    )


def _task(repo: Path, commit: str, acceptance_command: str | None) -> Task:
    return Task(
        id="t",
        repo=str(repo),
        base_commit=commit,
        instruction="Write ok and done to app.txt.",
        eval_command="grep ok app.txt",
        acceptance_command=acceptance_command,
        timeout_sec=60,
    )


def test_load_task_reads_optional_acceptance_command(tmp_path: Path):
    task_file = tmp_path / "task.yaml"
    task_file.write_text(
        "id: t\nrepo: r\nbase_commit: c\ninstruction: i\neval_command: e\n"
        "acceptance_command: pytest acceptance\ntimeout_sec: 5\n",
        encoding="utf-8",
    )
    assert load_task(task_file).acceptance_command == "pytest acceptance"


def test_load_task_defaults_acceptance_command_to_none(tmp_path: Path):
    task_file = tmp_path / "task.yaml"
    task_file.write_text(
        "id: t\nrepo: r\nbase_commit: c\ninstruction: i\neval_command: e\ntimeout_sec: 5\n", encoding="utf-8"
    )
    assert load_task(task_file).acceptance_command is None


def test_run_records_eval_pass_with_requirement_miss(tmp_path: Path):
    repo = tmp_path / "repo"
    commit = _git_repo(repo, {"app.txt": "base\n"})
    task = _task(repo, commit, "grep ok app.txt && grep done app.txt")
    experiment = _experiment(
        [
            Agent(id="partial", adapter="shell", command="printf 'ok\\n' > app.txt"),
            Agent(id="complete", adapter="shell", command="printf 'ok\\ndone\\n' > app.txt"),
        ]
    )

    results_dir = run_experiment(experiment, {"t": task}, tmp_path / "results")

    runs = {
        run["agent_id"]: run
        for run in map(json.loads, (results_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines())
    }
    assert runs["partial"]["success"] is True
    assert runs["partial"]["requirement_met"] is False
    assert runs["partial"]["acceptance_exit_code"] != 0
    assert runs["complete"]["success"] is True
    assert runs["complete"]["requirement_met"] is True
    assert runs["complete"]["acceptance_exit_code"] == 0
    assert (Path(runs["partial"]["logs_dir"]) / "acceptance-stdout.log").exists()


def test_run_without_acceptance_leaves_requirement_unknown(tmp_path: Path):
    repo = tmp_path / "repo"
    commit = _git_repo(repo, {"app.txt": "base\n"})
    task = _task(repo, commit, None)
    experiment = _experiment([Agent(id="a", adapter="shell", command="printf 'ok\\n' > app.txt")])

    results_dir = run_experiment(experiment, {"t": task}, tmp_path / "results")

    run = json.loads((results_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert run["acceptance_exit_code"] is None
    assert run["requirement_met"] is None


def test_run_rejects_task_when_acceptance_already_passes_at_base(tmp_path: Path):
    repo = tmp_path / "repo"
    commit = _git_repo(repo, {"app.txt": "base\n"})
    task = _task(repo, commit, "grep base app.txt")
    experiment = _experiment([Agent(id="a", adapter="shell", command="true")])

    with pytest.raises(TaskValidationError, match="acceptance_command already passes"):
        run_experiment(experiment, {"t": task}, tmp_path / "results")


def test_run_rejects_task_when_acceptance_cannot_run_at_base(tmp_path: Path):
    repo = tmp_path / "repo"
    commit = _git_repo(repo, {"app.txt": "base\n"})
    task = _task(repo, commit, "definitely-not-an-agentlab-command")
    experiment = _experiment([Agent(id="a", adapter="shell", command="true")])

    with pytest.raises(TaskValidationError, match="acceptance_command could not run"):
        run_experiment(experiment, {"t": task}, tmp_path / "results")


def _write_runs(path: Path, runs: list[dict]) -> None:
    path.write_text("\n".join(json.dumps(run) for run in runs) + "\n", encoding="utf-8")


def _run(agent: str, success: bool, requirement_met, run_id: str) -> dict:
    return {
        "run_id": run_id,
        "task_id": "t",
        "agent_id": agent,
        "config_id": "baseline",
        "success": success,
        "requirement_met": requirement_met,
        "latency_sec": 1.0,
        "estimated_cost_usd": None,
    }


def test_report_counts_false_passes_and_bases_recommendation_on_requirements(tmp_path: Path):
    runs = [_run("partial", True, False, f"p{i}") for i in range(3)]
    runs += [_run("complete", True, True, f"c{i}") for i in range(3)]
    _write_runs(tmp_path / "runs.jsonl", runs)

    write_report(tmp_path)

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    baseline = summary["configs"]["baseline"]
    assert baseline["pass_rate"] == 1.0
    assert baseline["requirement_rate"] == 0.5
    assert baseline["tests_pass_requirement_miss"] == 3
    assert summary["agent_configs"]["partial/baseline"]["requirement_rate"] == 0.0
    assert summary["agent_configs"]["complete/baseline"]["requirement_rate"] == 1.0
    assert summary["false_pass_runs"] == ["p0", "p1", "p2"]

    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "| baseline | 6 | 6 | 100.0% | 50.0% |" in report
    assert "selectively enable" in report
    assert "keep" not in report.split("## Requirement Check")[0]
    assert "partial/baseline" in report
    assert "p0" in report


def test_report_without_acceptance_keeps_previous_behaviour(tmp_path: Path):
    runs = [_run("a", True, None, f"r{i}") for i in range(5)]
    _write_runs(tmp_path / "runs.jsonl", runs)

    write_report(tmp_path)

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["configs"]["baseline"]["requirement_rate"] is None
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "| keep |" in report
    assert "## Requirement Check" not in report


def test_spec_gap_example_flags_partial_agent(tmp_path: Path):
    repo_root = Path(__file__).resolve().parents[1]
    work = tmp_path / "spec-gap"
    shutil.copytree(repo_root / "examples" / "spec-gap", work)
    commit = _git_repo(work / "repo", {})
    task_dir = work / "tasks" / "discount"
    task_file = task_dir / "task.yaml"
    task_file.write_text(
        task_file.read_text(encoding="utf-8")
        .replace("BASE_COMMIT", commit)
        .replace("examples/spec-gap/repo", str(work / "repo"))
        .replace("ACCEPTANCE_DIR", str(task_dir / "acceptance")),
        encoding="utf-8",
    )
    experiment_file = work / "experiments" / "spec-gap.yaml"
    experiment_file.write_text(
        experiment_file.read_text(encoding="utf-8").replace("examples/spec-gap/tasks/discount", str(task_dir)),
        encoding="utf-8",
    )
    env = dict(os.environ, PYTHONPATH=str(repo_root / "src"))

    result = subprocess.run(
        [sys.executable, "-m", "agentlab", "run", str(experiment_file)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0, result.stderr
    summary = json.loads((tmp_path / "results" / "spec-gap" / "summary.json").read_text(encoding="utf-8"))
    assert summary["agent_configs"]["partial/baseline"]["pass_rate"] == 1.0
    assert summary["agent_configs"]["partial/baseline"]["requirement_rate"] == 0.0
    assert summary["agent_configs"]["complete/baseline"]["requirement_rate"] == 1.0
