from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .models import Agent, ExecutionConfig, Experiment, HarnessConfig, Task


def _read_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a YAML mapping")
    return data


def _require(data: dict[str, Any], key: str, path: Path) -> Any:
    if key not in data:
        raise ValueError(f"{path} is missing required key: {key}")
    return data[key]


def _require_mapping(data: dict[str, Any], key: str, path: Path) -> dict[str, Any]:
    value = _require(data, key, path)
    if not isinstance(value, dict):
        raise ValueError(f"{path} key must be a mapping: {key}")
    return value


def _require_list(data: dict[str, Any], key: str, path: Path) -> list[Any]:
    value = _require(data, key, path)
    if not isinstance(value, list):
        raise ValueError(f"{path} key must be a list: {key}")
    return value


def load_task(path: str | Path) -> Task:
    task_path = Path(path)
    data = _read_yaml(task_path)
    return Task(
        id=str(_require(data, "id", task_path)),
        repo=str(_require(data, "repo", task_path)),
        base_commit=str(_require(data, "base_commit", task_path)),
        instruction=str(_require(data, "instruction", task_path)),
        eval_command=str(_require(data, "eval_command", task_path)),
        timeout_sec=int(_require(data, "timeout_sec", task_path)),
        setup_command=data.get("setup_command"),
        metadata=dict(data.get("metadata") or {}),
    )


def _load_agent(data: dict[str, Any], path: Path) -> Agent:
    return Agent(
        id=str(_require(data, "id", path)),
        adapter=str(_require(data, "adapter", path)),
        command=data.get("command"),
        model=data.get("model"),
        extra={key: value for key, value in data.items() if key not in {"id", "adapter", "command", "model"}},
    )


def _tuple_of_strings(value: Any) -> tuple[str, ...]:
    if value in (None, False):
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, list):
        return tuple(str(item) for item in value)
    return ()


def _enabled(value: Any) -> bool:
    if value in (None, False):
        return False
    if isinstance(value, list):
        return bool(value)
    return bool(value)


def _load_harness_config(config_id: str, data: dict[str, Any]) -> HarnessConfig:
    rules_value = data.get("rules", False)
    hooks_value = data.get("hooks", False)
    skills_value = data.get("skills", False)
    return HarnessConfig(
        id=config_id,
        rules=_enabled(rules_value),
        hooks=_enabled(hooks_value),
        skills=_enabled(skills_value),
        rule_files=_tuple_of_strings(rules_value),
        hook_commands=_tuple_of_strings(hooks_value),
        skill_dirs=_tuple_of_strings(skills_value),
    )


def load_experiment(path: str | Path) -> Experiment:
    experiment_path = Path(path)
    data = _read_yaml(experiment_path)
    experiment_data = _require_mapping(data, "experiment", experiment_path)
    agents_data = _require_list(data, "agents", experiment_path)
    tasks_data = _require_mapping(data, "tasks", experiment_path)
    configs_data = _require_mapping(data, "configs", experiment_path)
    execution_data = data.get("execution") or {}
    if not isinstance(execution_data, dict):
        raise ValueError(f"{experiment_path} key must be a mapping: execution")

    return Experiment(
        id=str(_require(experiment_data, "id", experiment_path)),
        agents=[_load_agent(dict(agent), experiment_path) for agent in agents_data],
        tasks=[str(task) for task in _require_list(tasks_data, "include", experiment_path)],
        configs={
            config_id: _load_harness_config(config_id, dict(config_data))
            for config_id, config_data in configs_data.items()
        },
        execution=ExecutionConfig(
            repeats=int(execution_data.get("repeats", 1)),
            timeout_sec=int(execution_data.get("timeout_sec", 1800)),
            parallelism=int(execution_data.get("parallelism", 1)),
        ),
    )
