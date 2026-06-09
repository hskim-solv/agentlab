import os
import shutil
import subprocess
import sys
from pathlib import Path


def test_simple_example_runs(tmp_path: Path):
    repo_root = Path(__file__).resolve().parents[1]
    example_src = repo_root / "examples" / "simple"
    example_work = tmp_path / "simple"
    shutil.copytree(example_src, example_work)

    example_repo = example_work / "repo"
    subprocess.run(["git", "init", "-b", "main"], cwd=example_repo, check=True, capture_output=True, text=True)
    subprocess.run(
        ["git", "config", "user.email", "agentlab@example.test"],
        cwd=example_repo,
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Agent Lab"],
        cwd=example_repo,
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(["git", "add", "."], cwd=example_repo, check=True, capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", "example base"], cwd=example_repo, check=True, capture_output=True, text=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=example_repo, text=True).strip()

    task_dir = example_work / "tasks" / "change-file"
    task_file = task_dir / "task.yaml"
    task_text = task_file.read_text(encoding="utf-8").replace("BASE_COMMIT", commit).replace(
        "examples/simple/repo",
        str(example_repo),
    )
    task_file.write_text(task_text, encoding="utf-8")

    experiment_file = example_work / "experiments" / "ablation.yaml"
    experiment_text = experiment_file.read_text(encoding="utf-8").replace(
        "examples/simple/tasks/change-file",
        str(task_dir),
    )
    experiment_file.write_text(experiment_text, encoding="utf-8")

    env = os.environ.copy()
    env["PYTHONPATH"] = str(repo_root / "src")
    result = subprocess.run(
        [sys.executable, "-m", "agentlab", "run", str(experiment_file)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
    )

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "results" / "simple-ablation" / "report.md").exists()
