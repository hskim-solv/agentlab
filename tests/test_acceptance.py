import hashlib
import json
import os
import shutil
import subprocess
import sys
from dataclasses import replace
from itertools import product
from pathlib import Path

import pytest

from agentlab.cli import main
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


def test_recommendations_for_all_five_run_coverage_patterns(tmp_path: Path):
    # Oracle at the five-run decision threshold, independent of the report helpers.
    by_pass_count = ("revise", "revise", "selectively enable", "selectively enable", "keep", "keep")
    expected = {}
    runs = []
    for index, pattern in enumerate(product((True, False, None), repeat=5)):
        config = f"c{index}"
        if pattern.count(None) == 5:
            expected[config] = "keep"
        elif None in pattern:
            expected[config] = "inconclusive"
        else:
            expected[config] = by_pass_count[pattern.count(True)]
        for i, status in enumerate(pattern):
            runs.append(dict(_run("a", True, status, f"{config}-{i}"), config_id=config))
    _write_runs(tmp_path / "runs.jsonl", runs)
    write_report(tmp_path)

    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    rows = [line.split("|") for line in report.splitlines() if line.startswith("| c")]
    assert {row[1].strip(): row[-2].strip() for row in rows} == expected
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert {key: stats["recommendation"] for key, stats in summary["configs"].items()} == expected


def test_partial_coverage_requires_review_even_when_all_evals_fail(tmp_path: Path):
    runs = [_run("a", False, True, "checked")]
    runs += [_run("b", False, None, f"missing-{i}") for i in range(4)]
    _write_runs(tmp_path / "runs.jsonl", runs)
    write_report(tmp_path)

    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "| inconclusive |" in report
    assert "partial (1/5 checked)" in report
    assert "0/0" not in report
    assert "missing-3" in report
    assert "not recorded" in report


def test_review_after_partial_acceptance(tmp_path: Path):
    repo = tmp_path / "repo"
    commit = _git_repo(repo, {"app.txt": "base\n"})
    first = replace(_task(repo, commit, "grep -Fxq done app.txt"), id="done", eval_command="grep -Fxq ok app.txt")
    second = replace(first, id="ready", instruction="Write ok and ready to app.txt.", acceptance_command=None)
    partial = Agent(id="shell", adapter="shell", command="printf 'ok\\n' > app.txt")

    def trial(label, task, agent):
        tasks = {first.id: first, task.id: task}
        out = run_experiment(_experiment([agent], repeats=3), tasks, tmp_path / label)
        assert main(["report", str(out)]) == 0
        return json.loads((out / "summary.json").read_text(encoding="utf-8"))

    initial = trial("partial", second, partial)
    out = tmp_path / "partial"
    report = (out / "report.md").read_text(encoding="utf-8")
    assert "| inconclusive |" in report
    assert "partial (3/6 checked)" in report
    assert "Only 3 of 6 runs" in report
    assert initial["configs"]["baseline"]["requirement_rate"] is None
    assert initial["configs"]["baseline"]["cost_of_pass"] is None
    assert initial["false_pass_runs"] == [f"exp-done-shell-baseline-{i}" for i in range(3)]
    assert initial["reviews"] is None
    missing = [f"exp-ready-shell-baseline-{i}" for i in range(3)]
    assert initial["configs"]["baseline"]["unchecked_run_ids"] == missing
    assert all(run_id in report for run_id in missing)

    # One declared review action is associated with one triggering run, not all three repeats.
    second = replace(second, acceptance_command="grep -Fxq ready app.txt")
    raw = (out / "runs.jsonl").read_bytes()
    review = {
        "runs_sha256": hashlib.sha256(raw).hexdigest(),
        "events": [{"run_id": missing[0], "actor": "ai", "action": "add_check"}],
    }
    ledger = tmp_path / "reviews.json"
    ledger.write_text(json.dumps(review), encoding="utf-8")
    for _ in range(2):
        assert main(["report", str(out), "--reviews", str(ledger)]) == 0
        audited = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        assert audited == {
            **initial,
            "reviews": review,
            "reviews_sha256": hashlib.sha256(ledger.read_bytes()).hexdigest(),
        }
    assert (out / "runs.jsonl").read_bytes() == raw
    reviewed = (out / "report.md").read_text(encoding="utf-8")
    assert "Recorded interventions · 1" in reviewed
    assert "add_check" in reviewed

    checked = trial("checked", second, partial)["configs"]["baseline"]
    fixed = replace(partial, command="printf 'ok\\ndone\\nready\\n' > app.txt")
    corrected = trial("corrected", second, fixed)["configs"]["baseline"]
    print()
    for label, stats in [("partial", initial["configs"]["baseline"]), ("checked", checked), ("corrected", corrected)]:
        assert stats["successes"] == stats["runs"] == 6
        print(
            f"{label} | eval {stats['successes']}/{stats['runs']} | "
            f"accepted {stats['requirements_met']}/{stats['acceptance_runs']} | {stats['recommendation']}"
        )
    print("Recorded action", audited["reviews"]["events"][0])
    assert (checked["requirements_met"], checked["acceptance_runs"], checked["recommendation"]) == (0, 6, "revise")
    assert (corrected["requirements_met"], corrected["acceptance_runs"], corrected["recommendation"]) == (6, 6, "keep")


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


@pytest.mark.parametrize(("exit_code", "change"), [
    (126, "chmod -x check"), (127, "mv check moved"),
    (1, "true"), (0, "echo done >> app.txt"),
])
def test_unavailable_acceptance_and_controls(tmp_path: Path, exit_code: int, change: str):
    repo = tmp_path / "repo"
    commit = _git_repo(repo, {"app.txt": "base\n", "check": "#!/bin/sh\ngrep done app.txt\n"})
    task = replace(_task(repo, commit, "./check"), setup_command="chmod +x check")
    agent = Agent(id="shell", adapter="shell", command=f"echo ok > app.txt && {change}")
    results = run_experiment(_experiment([agent], repeats=5), {"t": task}, tmp_path / "results")
    write_report(results)

    runs = [json.loads(line) for line in (results / "runs.jsonl").read_text().splitlines()]
    assert len(runs) == 5
    assert all(row["success"] and row["acceptance_exit_code"] == exit_code for row in runs)
    summary = json.loads((results / "summary.json").read_text())
    stats = summary["configs"]["baseline"]
    if exit_code in (0, 1):
        assert stats["recommendation"] == ("keep" if exit_code == 0 else "revise")
        assert stats["acceptance_runs"] == 5
        assert len(summary["false_pass_runs"]) == 5 * exit_code
        assert stats["unavailable_checks"] == []
        return
    assert all(row["requirement_met"] is None for row in runs)
    assert summary["false_pass_runs"] == []
    assert stats["acceptance_runs"] == 0
    assert stats["recommendation"] == "inconclusive"
    assert summary["agent_configs"]["shell/baseline"]["recommendation"] == "inconclusive"
    report = (results / "report.md").read_text()
    for row in runs:
        assert f"`{row['run_id']}` (exit {exit_code})" in report


@pytest.mark.parametrize("value", [False, True, None])
def test_unavailable_acceptance_in_old_logs_overrides_verdict(tmp_path: Path, value):
    runs = [_run("shell", True, True, f"r{i}") for i in range(4)]
    runs.append(dict(_run("shell", True, value, "r4"), acceptance_exit_code=127))
    _write_runs(tmp_path / "runs.jsonl", runs)
    original = (tmp_path / "runs.jsonl").read_bytes()
    write_report(tmp_path)
    assert (tmp_path / "runs.jsonl").read_bytes() == original
    summary = json.loads((tmp_path / "summary.json").read_text())
    stats = summary["configs"]["baseline"]
    assert stats["acceptance_runs"] == 4
    assert stats["unchecked_run_ids"] == ["r4"]
    assert stats["unavailable_checks"] == [{"run_id": "r4", "exit_code": 127}]
    assert stats["requirement_rate"] is None
    assert stats["recommendation"] == "inconclusive"
    assert summary["false_pass_runs"] == []


@pytest.mark.parametrize("bad_code", ["127", False, 126.0, []])
def test_unavailable_acceptance_rejects_malformed_exit_code(tmp_path: Path, bad_code):
    run = dict(_run("shell", True, True, "bad"), acceptance_exit_code=bad_code)
    _write_runs(tmp_path / "runs.jsonl", [run])
    with pytest.raises(ValueError, match="acceptance_exit_code"):
        write_report(tmp_path)


@pytest.mark.parametrize("second_pass", [True, False])
def test_replayed_run_id_cannot_change_sample_size(tmp_path, second_pass):
    runs = [_run("a", True, True, "same"), _run("a", second_pass, second_pass, "same")]
    _write_runs(tmp_path / "runs.jsonl", runs)
    with pytest.raises(ValueError, match="duplicate run_id"):
        write_report(tmp_path)
    assert not (tmp_path / "summary.json").exists()
