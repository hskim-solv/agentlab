from __future__ import annotations

from pathlib import Path

from .models import HarnessConfig


def materialize_features(workspace: str | Path, config: HarnessConfig) -> None:
    workspace_path = Path(workspace)
    if config.rules:
        _materialize_rules(workspace_path, config.rule_files)


def _materialize_rules(workspace: Path, rule_files: tuple[str, ...]) -> None:
    if not rule_files:
        return

    combined = []
    for rule_file in rule_files:
        combined.append(Path(rule_file).read_text(encoding="utf-8").strip())

    (workspace / "AGENTS.md").write_text(
        "\n\n".join(combined).strip() + "\n",
        encoding="utf-8",
    )
