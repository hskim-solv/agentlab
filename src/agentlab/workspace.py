from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def prepare_workspace(repo: str | Path, base_commit: str, workspace: str | Path) -> Path:
    repo_path = Path(repo).resolve()
    workspace_path = Path(workspace).resolve()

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
