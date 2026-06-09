from pathlib import Path

from agentlab.config import load_experiment, load_task


def test_load_task_reads_minimum_yaml(tmp_path: Path):
    task_file = tmp_path / "task.yaml"
    task_file.write_text(
        """
id: auth-bug-001
repo: ../repo
base_commit: abc123
instruction: Fix login redirect behavior.
eval_command: pytest tests/auth
timeout_sec: 1800
metadata:
  task_type: bugfix
""".strip(),
        encoding="utf-8",
    )

    task = load_task(task_file)

    assert task.id == "auth-bug-001"
    assert task.repo == "../repo"
    assert task.base_commit == "abc123"
    assert task.eval_command == "pytest tests/auth"
    assert task.timeout_sec == 1800
    assert task.metadata["task_type"] == "bugfix"


def test_load_experiment_reads_agents_tasks_configs(tmp_path: Path):
    experiment_file = tmp_path / "experiment.yaml"
    experiment_file.write_text(
        """
experiment:
  id: exp-local
agents:
  - id: shell
    adapter: shell
    command: bash solve.sh
tasks:
  include:
    - tasks/auth-bug-001
configs:
  baseline:
    rules: false
    hooks: false
execution:
  repeats: 2
  timeout_sec: 600
""".strip(),
        encoding="utf-8",
    )

    experiment = load_experiment(experiment_file)

    assert experiment.id == "exp-local"
    assert experiment.agents[0].id == "shell"
    assert experiment.agents[0].adapter == "shell"
    assert experiment.tasks == ["tasks/auth-bug-001"]
    assert experiment.configs["baseline"].rules is False
    assert experiment.execution.repeats == 2
