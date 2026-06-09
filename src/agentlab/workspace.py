from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def prepare_workspace(repo: str | Path, base_commit: str, workspace: str | Path) -> Path:
    repo_path = Path(repo).resolve()
    workspace_path = Path(workspace).resolve()

    _reject_unsafe_workspace(repo_path, workspace_path)

    if workspace_path.exists():
        shutil.rmtree(workspace_path)

    workspace_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(repo_path, workspace_path, ignore=shutil.ignore_patterns(".git/worktrees"))
    subprocess.run(
        ["git", "checkout", "--detach", base_commit],
        cwd=workspace_path,
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["git", "reset", "--hard", base_commit],
        cwd=workspace_path,
        check=True,
        capture_output=True,
        text=True,
    )

    return workspace_path


def _reject_unsafe_workspace(repo_path: Path, workspace_path: Path) -> None:
    if workspace_path == repo_path:
        raise ValueError("workspace must not be the source repo")

    if _is_relative_to(repo_path, workspace_path):
        raise ValueError("workspace must not be an ancestor of the source repo")

    if _is_relative_to(workspace_path, repo_path):
        raise ValueError("workspace must not be inside the source repo")

    if workspace_path.parent == workspace_path:
        raise ValueError("workspace must not be the filesystem root")

    if workspace_path == Path.home().resolve():
        raise ValueError("workspace must not be the user home directory")


def _is_relative_to(path: Path, other: Path) -> bool:
    try:
        path.relative_to(other)
    except ValueError:
        return False
    return True
