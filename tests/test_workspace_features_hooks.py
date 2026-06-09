import subprocess
from pathlib import Path

import pytest

from agentlab.features import materialize_features
from agentlab.hooks import run_hook_commands
from agentlab.models import HarnessConfig
from agentlab.workspace import prepare_workspace


def make_repo(path: Path) -> None:
    subprocess.run(
        ["git", "init", "-b", "main"],
        cwd=path,
        check=True,
        capture_output=True,
        text=True,
    )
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
    (path / "app.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.txt"], cwd=path, check=True, capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=path, check=True, capture_output=True, text=True)


def test_prepare_workspace_checks_out_base_commit(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        text=True,
    ).strip()
    (repo / "app.txt").write_text("changed\n", encoding="utf-8")

    workspace = prepare_workspace(repo, commit, tmp_path / "runs" / "one")

    assert (workspace / "app.txt").read_text(encoding="utf-8") == "base\n"
    assert (
        subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=workspace, text=True).strip()
        == commit
    )
    assert (
        subprocess.check_output(["git", "branch", "--show-current"], cwd=workspace, text=True).strip()
        == ""
    )


def test_prepare_workspace_rejects_source_repo_as_workspace_without_deleting(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        text=True,
    ).strip()

    with pytest.raises(ValueError, match="source repo"):
        prepare_workspace(repo, commit, repo)

    assert (repo / "app.txt").read_text(encoding="utf-8") == "base\n"
    assert (repo / ".git").exists()


def test_prepare_workspace_rejects_workspace_inside_source_repo_without_creating_runs(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=repo,
        text=True,
    ).strip()

    with pytest.raises(ValueError, match="inside the source repo"):
        prepare_workspace(repo, commit, repo / "runs" / "one")

    assert not (repo / "runs").exists()
    assert subprocess.check_output(["git", "status", "--short"], cwd=repo, text=True) == ""


def test_materialize_rules_writes_agents_md(tmp_path: Path):
    rules = tmp_path / "rules.md"
    rules.write_text("Run focused tests before finishing.\n", encoding="utf-8")
    config = HarnessConfig(id="rules_only", rules=True, rule_files=(str(rules),))

    materialize_features(tmp_path, config)

    assert (
        (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
        == "Run focused tests before finishing.\n"
    )


def test_materialize_rules_combines_multiple_rule_files(tmp_path: Path):
    first = tmp_path / "first.md"
    second = tmp_path / "second.md"
    first.write_text("Run focused tests.\n", encoding="utf-8")
    second.write_text("Report evidence.\n", encoding="utf-8")
    config = HarnessConfig(id="rules_only", rules=True, rule_files=(str(first), str(second)))

    materialize_features(tmp_path, config)

    assert (
        (tmp_path / "AGENTS.md").read_text(encoding="utf-8")
        == "Run focused tests.\n\nReport evidence.\n"
    )


def test_materialize_rules_skips_agents_md_when_rules_disabled(tmp_path: Path):
    rules = tmp_path / "rules.md"
    rules.write_text("Run focused tests before finishing.\n", encoding="utf-8")
    config = HarnessConfig(id="baseline", rules=False, rule_files=(str(rules),))

    materialize_features(tmp_path, config)

    assert not (tmp_path / "AGENTS.md").exists()


def test_run_hook_commands_records_events(tmp_path: Path):
    events = run_hook_commands(["printf hook-ok"], tmp_path, tmp_path / "logs")

    assert len(events) == 1
    assert events[0].name == "hook-0"
    assert events[0].command == "printf hook-ok"
    assert events[0].exit_code == 0
    assert Path(events[0].stdout_path).is_absolute()
    assert Path(events[0].stderr_path).is_absolute()
    assert Path(events[0].stdout_path).read_text(encoding="utf-8") == "hook-ok"
    assert Path(events[0].stderr_path).read_text(encoding="utf-8") == ""


def test_run_hook_commands_records_failure_output(tmp_path: Path):
    events = run_hook_commands(
        ["printf fail-out; printf fail-err >&2; exit 7"],
        tmp_path,
        tmp_path / "logs",
    )

    assert len(events) == 1
    assert events[0].exit_code == 7
    assert Path(events[0].stdout_path).read_text(encoding="utf-8") == "fail-out"
    assert Path(events[0].stderr_path).read_text(encoding="utf-8") == "fail-err"
