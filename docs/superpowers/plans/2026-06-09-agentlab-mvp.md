# Agentlab MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first local CLI loop for `agentlab`: generate a rules/hooks ablation matrix, run shell/Codex/Claude Code adapters on local tasks, evaluate deterministic commands, and write JSON/Markdown reports.

**Architecture:** Use a small Python CLI with focused modules for data models, config loading, matrix generation, adapter invocation, workspace preparation, hook execution, run orchestration, and reporting. Keep adapter-specific behavior isolated so Codex CLI and Claude Code can run the same logical task/config matrix while reporting materialization gaps honestly.

**Tech Stack:** Python 3.11+, `argparse`, `dataclasses`, `subprocess`, `pathlib`, `json`, `PyYAML`, `pytest`.

---

## File Structure

- Create: `pyproject.toml`  
  Package metadata, runtime dependency on `PyYAML`, test dependency on `pytest`, console script entrypoint.
- Create: `src/agentlab/__init__.py`  
  Package version.
- Create: `src/agentlab/__main__.py`  
  Enables `python -m agentlab`.
- Create: `src/agentlab/cli.py`  
  `argparse` command surface for `init`, `matrix generate`, `run`, and `report`.
- Create: `src/agentlab/models.py`  
  Dataclasses for tasks, agents, harness configs, experiments, hook events, and run results.
- Create: `src/agentlab/config.py`  
  YAML/JSON loading and validation from task and experiment files.
- Create: `src/agentlab/matrix.py`  
  Deterministic ablation matrix generation for rules/hooks and optional skills.
- Create: `src/agentlab/workspace.py`  
  Creates isolated run workspaces from local repo paths at base commits.
- Create: `src/agentlab/hooks.py`  
  Executes configured pre/post scripts and records hook events.
- Create: `src/agentlab/features.py`  
  Materializes logical rules/hooks/skills into a run workspace.
- Create: `src/agentlab/adapters/__init__.py`  
  Adapter exports.
- Create: `src/agentlab/adapters/base.py`  
  Adapter protocol and common run helper types.
- Create: `src/agentlab/adapters/shell.py`  
  Smoke-test adapter that runs a configured shell command.
- Create: `src/agentlab/adapters/codex_cli.py`  
  Codex CLI command builder and invocation.
- Create: `src/agentlab/adapters/claude_code.py`  
  Claude Code command builder and invocation.
- Create: `src/agentlab/runner.py`  
  Orchestrates task/config/agent/repeat execution and writes `runs.jsonl`.
- Create: `src/agentlab/report.py`  
  Aggregates runs into `summary.json` and `report.md`.
- Create: `tests/` files listed in each task.  
  Unit and smoke tests for the implementation.
- Create: `examples/simple/` files listed in Task 8.  
  Minimal task set that runs without external coding-agent credentials using the shell adapter.

## Task 1: Python Package and CLI Skeleton

**Files:**
- Create: `pyproject.toml`
- Create: `src/agentlab/__init__.py`
- Create: `src/agentlab/__main__.py`
- Create: `src/agentlab/cli.py`
- Create: `tests/test_cli.py`

- [ ] **Step 1: Write failing CLI tests**

Create `tests/test_cli.py`:

```python
from agentlab.cli import build_parser


def test_parser_exposes_top_level_commands():
    parser = build_parser()

    init_args = parser.parse_args(["init"])
    matrix_args = parser.parse_args(["matrix", "generate", "--features", "rules,hooks", "--output", "exp.yaml"])
    run_args = parser.parse_args(["run", "experiment.yaml"])
    report_args = parser.parse_args(["report", "results/latest"])

    assert init_args.command == "init"
    assert matrix_args.command == "matrix"
    assert matrix_args.matrix_command == "generate"
    assert matrix_args.features == "rules,hooks"
    assert matrix_args.output == "exp.yaml"
    assert run_args.command == "run"
    assert run_args.experiment == "experiment.yaml"
    assert report_args.command == "report"
    assert report_args.results_dir == "results/latest"
```

- [ ] **Step 2: Run the CLI test and verify it fails**

Run:

```bash
pytest tests/test_cli.py -q
```

Expected:

```text
ModuleNotFoundError: No module named 'agentlab'
```

- [ ] **Step 3: Add package scaffold**

Create `pyproject.toml`:

```toml
[build-system]
requires = ["setuptools>=69", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "agentlab"
version = "0.1.0"
description = "Local-first ablation lab for coding-agent harness configuration."
requires-python = ">=3.11"
dependencies = ["PyYAML>=6.0.2"]

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[project.scripts]
agentlab = "agentlab.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

Create `src/agentlab/__init__.py`:

```python
__version__ = "0.1.0"
```

Create `src/agentlab/__main__.py`:

```python
from .cli import main


if __name__ == "__main__":
    raise SystemExit(main())
```

Create `src/agentlab/cli.py`:

```python
from __future__ import annotations

import argparse
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agentlab")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init")

    matrix_parser = subparsers.add_parser("matrix")
    matrix_subparsers = matrix_parser.add_subparsers(dest="matrix_command", required=True)
    matrix_generate = matrix_subparsers.add_parser("generate")
    matrix_generate.add_argument("--features", required=True)
    matrix_generate.add_argument("--output", required=True)

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("experiment")

    report_parser = subparsers.add_parser("report")
    report_parser.add_argument("results_dir")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        Path("agentlab").mkdir(exist_ok=True)
        Path("agentlab/tasks").mkdir(exist_ok=True)
        Path("agentlab/experiments").mkdir(exist_ok=True)
        return 0

    parser.error(f"command not wired yet: {args.command}")
    return 2
```

- [ ] **Step 4: Run the CLI test and verify it passes**

Run:

```bash
pytest tests/test_cli.py -q
```

Expected:

```text
1 passed
```

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml src/agentlab tests/test_cli.py
git commit -m "Create the agentlab CLI package scaffold" -m "Constraint: Start with a minimal Python CLI before runner behavior exists.
Rejected: Typer dependency | argparse is enough for the first CLI surface.
Confidence: high
Scope-risk: narrow
Directive: Keep command wiring thin and move behavior into focused modules.
Tested: pytest tests/test_cli.py -q
Not-tested: End-to-end experiment execution."
```

## Task 2: Models and Config Loading

**Files:**
- Create: `src/agentlab/models.py`
- Create: `src/agentlab/config.py`
- Create: `tests/test_config.py`

- [ ] **Step 1: Write failing config/model tests**

Create `tests/test_config.py`:

```python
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
```

- [ ] **Step 2: Run the config tests and verify they fail**

Run:

```bash
pytest tests/test_config.py -q
```

Expected:

```text
ModuleNotFoundError: No module named 'agentlab.config'
```

- [ ] **Step 3: Add dataclasses**

Create `src/agentlab/models.py`:

```python
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Task:
    id: str
    repo: str
    base_commit: str
    instruction: str
    eval_command: str
    timeout_sec: int
    setup_command: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Agent:
    id: str
    adapter: str
    command: str | None = None
    model: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class HarnessConfig:
    id: str
    rules: bool = False
    hooks: bool = False
    skills: bool = False
    rule_files: tuple[str, ...] = ()
    hook_commands: tuple[str, ...] = ()
    skill_dirs: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExecutionConfig:
    repeats: int = 1
    timeout_sec: int = 1800
    parallelism: int = 1


@dataclass(frozen=True)
class Experiment:
    id: str
    agents: list[Agent]
    tasks: list[str]
    configs: dict[str, HarnessConfig]
    execution: ExecutionConfig


@dataclass(frozen=True)
class HookEvent:
    name: str
    command: str
    exit_code: int
    stdout_path: str
    stderr_path: str


@dataclass(frozen=True)
class RunResult:
    run_id: str
    task_id: str
    agent_id: str
    config_id: str
    repeat_index: int
    success: bool
    agent_exit_code: int
    eval_exit_code: int
    latency_sec: float
    workspace: str
    logs_dir: str
    diff_path: str
    hook_events: list[HookEvent] = field(default_factory=list)
    tokens_input: int | None = None
    tokens_output: int | None = None
    estimated_cost_usd: float | None = None

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "config_id": self.config_id,
            "repeat_index": self.repeat_index,
            "success": self.success,
            "agent_exit_code": self.agent_exit_code,
            "eval_exit_code": self.eval_exit_code,
            "latency_sec": self.latency_sec,
            "workspace": self.workspace,
            "logs_dir": self.logs_dir,
            "diff_path": self.diff_path,
            "hook_events": [event.__dict__ for event in self.hook_events],
            "tokens_input": self.tokens_input,
            "tokens_output": self.tokens_output,
            "estimated_cost_usd": self.estimated_cost_usd,
        }
```

- [ ] **Step 4: Add YAML config loaders**

Create `src/agentlab/config.py`:

```python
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


def _load_agent(data: dict[str, Any]) -> Agent:
    return Agent(
        id=str(data["id"]),
        adapter=str(data["adapter"]),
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


def _load_harness_config(config_id: str, data: dict[str, Any]) -> HarnessConfig:
    rules_value = data.get("rules", False)
    hooks_value = data.get("hooks", False)
    skills_value = data.get("skills", False)
    return HarnessConfig(
        id=config_id,
        rules=bool(rules_value),
        hooks=bool(hooks_value),
        skills=bool(skills_value),
        rule_files=_tuple_of_strings(rules_value),
        hook_commands=_tuple_of_strings(hooks_value),
        skill_dirs=_tuple_of_strings(skills_value),
    )


def load_experiment(path: str | Path) -> Experiment:
    experiment_path = Path(path)
    data = _read_yaml(experiment_path)
    experiment_data = dict(_require(data, "experiment", experiment_path))
    agents_data = list(_require(data, "agents", experiment_path))
    tasks_data = dict(_require(data, "tasks", experiment_path))
    configs_data = dict(_require(data, "configs", experiment_path))
    execution_data = dict(data.get("execution") or {})

    return Experiment(
        id=str(_require(experiment_data, "id", experiment_path)),
        agents=[_load_agent(dict(agent)) for agent in agents_data],
        tasks=[str(task) for task in tasks_data.get("include", [])],
        configs={config_id: _load_harness_config(config_id, dict(config_data)) for config_id, config_data in configs_data.items()},
        execution=ExecutionConfig(
            repeats=int(execution_data.get("repeats", 1)),
            timeout_sec=int(execution_data.get("timeout_sec", 1800)),
            parallelism=int(execution_data.get("parallelism", 1)),
        ),
    )
```

- [ ] **Step 5: Run config tests and verify they pass**

Run:

```bash
pytest tests/test_config.py -q
```

Expected:

```text
2 passed
```

- [ ] **Step 6: Commit**

```bash
git add src/agentlab/models.py src/agentlab/config.py tests/test_config.py pyproject.toml
git commit -m "Add experiment and task config loading" -m "Constraint: MVP config must support local YAML tasks and experiments.
Rejected: JSON-only config | contradicts the design spec task format.
Confidence: high
Scope-risk: narrow
Directive: Keep validation explicit and fail early on missing required keys.
Tested: pytest tests/test_config.py -q
Not-tested: Full runner execution."
```

## Task 3: Matrix Generation

**Files:**
- Create: `src/agentlab/matrix.py`
- Modify: `src/agentlab/cli.py`
- Create: `tests/test_matrix.py`
- Create: `tests/test_cli_matrix.py`

- [ ] **Step 1: Write failing matrix tests**

Create `tests/test_matrix.py`:

```python
from agentlab.matrix import generate_matrix


def test_generate_rules_hooks_matrix():
    configs = generate_matrix(["rules", "hooks"])

    assert list(configs) == [
        "baseline",
        "rules_only",
        "hooks_only",
        "full",
        "full_minus_rules",
        "full_minus_hooks",
    ]
    assert configs["baseline"].rules is False
    assert configs["rules_only"].rules is True
    assert configs["hooks_only"].hooks is True
    assert configs["full"].rules is True
    assert configs["full"].hooks is True
    assert configs["full_minus_rules"].rules is False
    assert configs["full_minus_rules"].hooks is True
```

Create `tests/test_cli_matrix.py`:

```python
from pathlib import Path

from agentlab.cli import main


def test_matrix_generate_writes_yaml(tmp_path: Path):
    output = tmp_path / "ablation.yaml"

    exit_code = main(["matrix", "generate", "--features", "rules,hooks", "--output", str(output)])

    text = output.read_text(encoding="utf-8")
    assert exit_code == 0
    assert "baseline:" in text
    assert "rules_only:" in text
    assert "full_minus_hooks:" in text
```

- [ ] **Step 2: Run matrix tests and verify they fail**

Run:

```bash
pytest tests/test_matrix.py tests/test_cli_matrix.py -q
```

Expected:

```text
ModuleNotFoundError: No module named 'agentlab.matrix'
```

- [ ] **Step 3: Implement matrix generation**

Create `src/agentlab/matrix.py`:

```python
from __future__ import annotations

from collections import OrderedDict

from .models import HarnessConfig


SUPPORTED_FEATURES = {"rules", "hooks", "skills"}


def generate_matrix(features: list[str]) -> "OrderedDict[str, HarnessConfig]":
    clean_features = [feature.strip() for feature in features if feature.strip()]
    unknown = sorted(set(clean_features) - SUPPORTED_FEATURES)
    if unknown:
        raise ValueError(f"unsupported feature(s): {', '.join(unknown)}")

    configs: "OrderedDict[str, HarnessConfig]" = OrderedDict()
    configs["baseline"] = _config("baseline", set())

    for feature in clean_features:
        configs[f"{feature}_only"] = _config(f"{feature}_only", {feature})

    configs["full"] = _config("full", set(clean_features))

    for feature in clean_features:
        enabled = set(clean_features)
        enabled.remove(feature)
        configs[f"full_minus_{feature}"] = _config(f"full_minus_{feature}", enabled)

    return configs


def _config(config_id: str, enabled: set[str]) -> HarnessConfig:
    return HarnessConfig(
        id=config_id,
        rules="rules" in enabled,
        hooks="hooks" in enabled,
        skills="skills" in enabled,
    )
```

- [ ] **Step 4: Wire `agentlab matrix generate`**

Modify `src/agentlab/cli.py`:

```python
from __future__ import annotations

import argparse
from pathlib import Path

import yaml

from .matrix import generate_matrix


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="agentlab")
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("init")

    matrix_parser = subparsers.add_parser("matrix")
    matrix_subparsers = matrix_parser.add_subparsers(dest="matrix_command", required=True)
    matrix_generate = matrix_subparsers.add_parser("generate")
    matrix_generate.add_argument("--features", required=True)
    matrix_generate.add_argument("--output", required=True)

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("experiment")

    report_parser = subparsers.add_parser("report")
    report_parser.add_argument("results_dir")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        Path("agentlab").mkdir(exist_ok=True)
        Path("agentlab/tasks").mkdir(exist_ok=True)
        Path("agentlab/experiments").mkdir(exist_ok=True)
        return 0

    if args.command == "matrix" and args.matrix_command == "generate":
        features = [feature.strip() for feature in args.features.split(",")]
        configs = generate_matrix(features)
        output = {
            "configs": {
                config_id: {
                    "rules": config.rules,
                    "hooks": config.hooks,
                    "skills": config.skills,
                }
                for config_id, config in configs.items()
            }
        }
        Path(args.output).write_text(yaml.safe_dump(output, sort_keys=False), encoding="utf-8")
        return 0

    parser.error(f"command not wired yet: {args.command}")
    return 2
```

- [ ] **Step 5: Run matrix tests and verify they pass**

Run:

```bash
pytest tests/test_matrix.py tests/test_cli_matrix.py -q
```

Expected:

```text
2 passed
```

- [ ] **Step 6: Commit**

```bash
git add src/agentlab/matrix.py src/agentlab/cli.py tests/test_matrix.py tests/test_cli_matrix.py
git commit -m "Generate harness ablation matrices" -m "Constraint: MVP matrix covers rules and hooks, with skills only when requested.
Rejected: Full factorial generator | leave-one-out plus feature-only configs is enough for the first product loop.
Confidence: high
Scope-risk: narrow
Directive: Keep matrix order deterministic for stable reports.
Tested: pytest tests/test_matrix.py tests/test_cli_matrix.py -q
Not-tested: End-to-end task execution."
```

## Task 4: Adapter Command Builders

**Files:**
- Create: `src/agentlab/adapters/__init__.py`
- Create: `src/agentlab/adapters/base.py`
- Create: `src/agentlab/adapters/shell.py`
- Create: `src/agentlab/adapters/codex_cli.py`
- Create: `src/agentlab/adapters/claude_code.py`
- Create: `tests/test_adapters.py`

- [ ] **Step 1: Write failing adapter tests**

Create `tests/test_adapters.py`:

```python
from pathlib import Path

from agentlab.adapters.claude_code import ClaudeCodeAdapter
from agentlab.adapters.codex_cli import CodexCliAdapter
from agentlab.adapters.shell import ShellAdapter
from agentlab.models import Agent, HarnessConfig, Task


def sample_task() -> Task:
    return Task(
        id="task-1",
        repo=".",
        base_commit="HEAD",
        instruction="Fix the issue.",
        eval_command="pytest",
        timeout_sec=300,
    )


def test_shell_adapter_uses_configured_command(tmp_path: Path):
    adapter = ShellAdapter()
    command = adapter.build_command(Agent(id="shell", adapter="shell", command="bash solve.sh"), sample_task(), HarnessConfig(id="baseline"), tmp_path)

    assert command == ["bash", "-lc", "bash solve.sh"]


def test_codex_adapter_uses_exec_cd_and_ephemeral(tmp_path: Path):
    adapter = CodexCliAdapter()
    command = adapter.build_command(Agent(id="codex", adapter="codex_cli"), sample_task(), HarnessConfig(id="baseline"), tmp_path)

    assert command[:2] == ["codex", "exec"]
    assert "--cd" in command
    assert str(tmp_path) in command
    assert "--ephemeral" in command
    assert "--json" in command


def test_claude_adapter_uses_print_json_and_no_session_persistence(tmp_path: Path):
    adapter = ClaudeCodeAdapter()
    command = adapter.build_command(Agent(id="claude", adapter="claude_code"), sample_task(), HarnessConfig(id="baseline"), tmp_path)

    assert command[:2] == ["claude", "--print"]
    assert "--output-format" in command
    assert "json" in command
    assert "--no-session-persistence" in command
```

- [ ] **Step 2: Run adapter tests and verify they fail**

Run:

```bash
pytest tests/test_adapters.py -q
```

Expected:

```text
ModuleNotFoundError: No module named 'agentlab.adapters'
```

- [ ] **Step 3: Add adapter protocol and shell adapter**

Create `src/agentlab/adapters/base.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from agentlab.models import Agent, HarnessConfig, Task


@dataclass(frozen=True)
class AdapterRun:
    command: list[str]
    prompt: str
    cwd: Path
    timeout_sec: int


class AgentAdapter(Protocol):
    name: str

    def build_prompt(self, task: Task, config: HarnessConfig) -> str:
        ...

    def build_command(self, agent: Agent, task: Task, config: HarnessConfig, workspace: Path) -> list[str]:
        ...
```

Create `src/agentlab/adapters/shell.py`:

```python
from __future__ import annotations

from pathlib import Path

from agentlab.models import Agent, HarnessConfig, Task


class ShellAdapter:
    name = "shell"

    def build_prompt(self, task: Task, config: HarnessConfig) -> str:
        return task.instruction

    def build_command(self, agent: Agent, task: Task, config: HarnessConfig, workspace: Path) -> list[str]:
        if not agent.command:
            raise ValueError("shell adapter requires agent.command")
        return ["bash", "-lc", agent.command]
```

- [ ] **Step 4: Add Codex and Claude Code command builders**

Create `src/agentlab/adapters/codex_cli.py`:

```python
from __future__ import annotations

from pathlib import Path

from agentlab.models import Agent, HarnessConfig, Task


class CodexCliAdapter:
    name = "codex_cli"

    def build_prompt(self, task: Task, config: HarnessConfig) -> str:
        return task.instruction

    def build_command(self, agent: Agent, task: Task, config: HarnessConfig, workspace: Path) -> list[str]:
        command = [
            "codex",
            "exec",
            "--cd",
            str(workspace),
            "--sandbox",
            "workspace-write",
            "--ask-for-approval",
            "never",
            "--ephemeral",
            "--json",
        ]
        if agent.model:
            command.extend(["--model", agent.model])
        command.append(self.build_prompt(task, config))
        return command
```

Create `src/agentlab/adapters/claude_code.py`:

```python
from __future__ import annotations

from pathlib import Path

from agentlab.models import Agent, HarnessConfig, Task


class ClaudeCodeAdapter:
    name = "claude_code"

    def build_prompt(self, task: Task, config: HarnessConfig) -> str:
        return task.instruction

    def build_command(self, agent: Agent, task: Task, config: HarnessConfig, workspace: Path) -> list[str]:
        command = [
            "claude",
            "--print",
            "--output-format",
            "json",
            "--no-session-persistence",
            "--permission-mode",
            "dontAsk",
        ]
        if agent.model:
            command.extend(["--model", agent.model])
        command.append(self.build_prompt(task, config))
        return command
```

Create `src/agentlab/adapters/__init__.py`:

```python
from .claude_code import ClaudeCodeAdapter
from .codex_cli import CodexCliAdapter
from .shell import ShellAdapter


def get_adapter(name: str):
    adapters = {
        "shell": ShellAdapter(),
        "codex_cli": CodexCliAdapter(),
        "claude_code": ClaudeCodeAdapter(),
    }
    if name not in adapters:
        raise ValueError(f"unknown adapter: {name}")
    return adapters[name]
```

- [ ] **Step 5: Run adapter tests and verify they pass**

Run:

```bash
pytest tests/test_adapters.py -q
```

Expected:

```text
3 passed
```

- [ ] **Step 6: Commit**

```bash
git add src/agentlab/adapters tests/test_adapters.py
git commit -m "Add shell Codex and Claude adapter command builders" -m "Constraint: Codex CLI 0.138.0 exposes codex exec; Claude Code 2.1.169 exposes claude --print.
Rejected: Running real coding agents in unit tests | credentials and network make those tests unstable.
Confidence: medium
Scope-risk: moderate
Directive: Treat command builders as covered by unit tests and real adapter invocations as smoke tests.
Tested: pytest tests/test_adapters.py -q
Not-tested: Live Codex or Claude Code task solving."
```

## Task 5: Workspace, Features, and Hook Execution

**Files:**
- Create: `src/agentlab/workspace.py`
- Create: `src/agentlab/features.py`
- Create: `src/agentlab/hooks.py`
- Create: `tests/test_workspace_features_hooks.py`

- [ ] **Step 1: Write failing workspace/features/hooks tests**

Create `tests/test_workspace_features_hooks.py`:

```python
import subprocess
from pathlib import Path

from agentlab.features import materialize_features
from agentlab.hooks import run_hook_commands
from agentlab.models import HarnessConfig
from agentlab.workspace import prepare_workspace


def make_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=path, check=True, capture_output=True, text=True)
    (path / "app.txt").write_text("base\n", encoding="utf-8")
    subprocess.run(["git", "add", "app.txt"], cwd=path, check=True, capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", "base"], cwd=path, check=True, capture_output=True, text=True)


def test_prepare_workspace_checks_out_base_commit(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    make_repo(repo)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()

    workspace = prepare_workspace(repo, commit, tmp_path / "runs" / "one")

    assert (workspace / "app.txt").read_text(encoding="utf-8") == "base\n"


def test_materialize_rules_writes_agents_md(tmp_path: Path):
    rules = tmp_path / "rules.md"
    rules.write_text("Run focused tests before finishing.\n", encoding="utf-8")
    config = HarnessConfig(id="rules_only", rules=True, rule_files=(str(rules),))

    materialize_features(tmp_path, config)

    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == "Run focused tests before finishing.\n"


def test_run_hook_commands_records_events(tmp_path: Path):
    events = run_hook_commands(["printf hook-ok"], tmp_path, tmp_path / "logs")

    assert len(events) == 1
    assert events[0].exit_code == 0
    assert Path(events[0].stdout_path).read_text(encoding="utf-8") == "hook-ok"
```

- [ ] **Step 2: Run workspace/features/hooks tests and verify they fail**

Run:

```bash
pytest tests/test_workspace_features_hooks.py -q
```

Expected:

```text
ModuleNotFoundError: No module named 'agentlab.features'
```

- [ ] **Step 3: Implement workspace preparation**

Create `src/agentlab/workspace.py`:

```python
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
    subprocess.run(["git", "checkout", "--detach", base_commit], cwd=workspace_path, check=True, capture_output=True, text=True)
    subprocess.run(["git", "reset", "--hard", base_commit], cwd=workspace_path, check=True, capture_output=True, text=True)
    return workspace_path
```

- [ ] **Step 4: Implement feature materialization**

Create `src/agentlab/features.py`:

```python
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
    (workspace / "AGENTS.md").write_text("\n\n".join(combined).strip() + "\n", encoding="utf-8")
```

- [ ] **Step 5: Implement hook execution**

Create `src/agentlab/hooks.py`:

```python
from __future__ import annotations

import subprocess
from pathlib import Path

from .models import HookEvent


def run_hook_commands(commands: list[str] | tuple[str, ...], cwd: str | Path, logs_dir: str | Path) -> list[HookEvent]:
    cwd_path = Path(cwd)
    logs_path = Path(logs_dir)
    logs_path.mkdir(parents=True, exist_ok=True)
    events: list[HookEvent] = []

    for index, command in enumerate(commands):
        result = subprocess.run(["bash", "-lc", command], cwd=cwd_path, capture_output=True, text=True)
        stdout_path = logs_path / f"hook-{index}-stdout.log"
        stderr_path = logs_path / f"hook-{index}-stderr.log"
        stdout_path.write_text(result.stdout, encoding="utf-8")
        stderr_path.write_text(result.stderr, encoding="utf-8")
        events.append(
            HookEvent(
                name=f"hook-{index}",
                command=command,
                exit_code=result.returncode,
                stdout_path=str(stdout_path),
                stderr_path=str(stderr_path),
            )
        )

    return events
```

- [ ] **Step 6: Run workspace/features/hooks tests and verify they pass**

Run:

```bash
pytest tests/test_workspace_features_hooks.py -q
```

Expected:

```text
3 passed
```

- [ ] **Step 7: Commit**

```bash
git add src/agentlab/workspace.py src/agentlab/features.py src/agentlab/hooks.py tests/test_workspace_features_hooks.py
git commit -m "Prepare workspaces and materialize harness features" -m "Constraint: MVP runs trusted local repos and local hook scripts.
Rejected: Docker-only isolation | raises setup cost before the local loop is proven.
Confidence: medium
Scope-risk: moderate
Directive: Keep .omx and other runtime artifacts ignored by default in example repos.
Tested: pytest tests/test_workspace_features_hooks.py -q
Not-tested: Native Codex or Claude hook systems."
```

## Task 6: Runner and `agentlab run`

**Files:**
- Create: `src/agentlab/runner.py`
- Modify: `src/agentlab/cli.py`
- Create: `tests/test_runner.py`

- [ ] **Step 1: Write failing runner test**

Create `tests/test_runner.py`:

```python
import json
import subprocess
from pathlib import Path

from agentlab.models import Agent, ExecutionConfig, Experiment, HarnessConfig, Task
from agentlab.runner import run_experiment


def make_repo(path: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=path, check=True, capture_output=True, text=True)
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
    assert Path(runs[0]["diff_path"]).exists()
```

- [ ] **Step 2: Run runner test and verify it fails**

Run:

```bash
pytest tests/test_runner.py -q
```

Expected:

```text
ModuleNotFoundError: No module named 'agentlab.runner'
```

- [ ] **Step 3: Implement run orchestration**

Create `src/agentlab/runner.py`:

```python
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from .adapters import get_adapter
from .features import materialize_features
from .hooks import run_hook_commands
from .models import Experiment, RunResult, Task
from .workspace import prepare_workspace


def run_experiment(experiment: Experiment, tasks: dict[str, Task], results_dir: str | Path) -> Path:
    results_path = Path(results_dir)
    results_path.mkdir(parents=True, exist_ok=True)
    runs_path = results_path / "runs.jsonl"

    with runs_path.open("w", encoding="utf-8") as runs_file:
        for task in tasks.values():
            for agent in experiment.agents:
                for config in experiment.configs.values():
                    for repeat_index in range(experiment.execution.repeats):
                        result = _run_one(experiment.id, task, agent, config, repeat_index, results_path)
                        runs_file.write(json.dumps(result.to_json_dict(), sort_keys=True) + "\n")

    return results_path


def _run_one(experiment_id: str, task: Task, agent, config, repeat_index: int, results_path: Path) -> RunResult:
    run_id = f"{experiment_id}-{task.id}-{agent.id}-{config.id}-{repeat_index}"
    workspace = prepare_workspace(task.repo, task.base_commit, results_path / "workspaces" / run_id)
    logs_dir = results_path / "logs" / run_id
    logs_dir.mkdir(parents=True, exist_ok=True)
    materialize_features(workspace, config)

    hook_events = []
    if config.hooks:
        hook_events.extend(run_hook_commands(config.hook_commands, workspace, logs_dir / "hooks-before"))

    adapter = get_adapter(agent.adapter)
    command = adapter.build_command(agent, task, config, workspace)
    started = time.monotonic()
    agent_result = subprocess.run(command, cwd=workspace, capture_output=True, text=True, timeout=task.timeout_sec)
    latency_sec = time.monotonic() - started
    (logs_dir / "agent-stdout.log").write_text(agent_result.stdout, encoding="utf-8")
    (logs_dir / "agent-stderr.log").write_text(agent_result.stderr, encoding="utf-8")

    if config.hooks:
        hook_events.extend(run_hook_commands(config.hook_commands, workspace, logs_dir / "hooks-after"))

    eval_result = subprocess.run(["bash", "-lc", task.eval_command], cwd=workspace, capture_output=True, text=True, timeout=task.timeout_sec)
    (logs_dir / "eval-stdout.log").write_text(eval_result.stdout, encoding="utf-8")
    (logs_dir / "eval-stderr.log").write_text(eval_result.stderr, encoding="utf-8")

    diff_path = logs_dir / "diff.patch"
    diff = subprocess.run(["git", "diff", "--binary"], cwd=workspace, capture_output=True, text=True)
    diff_path.write_text(diff.stdout, encoding="utf-8")

    return RunResult(
        run_id=run_id,
        task_id=task.id,
        agent_id=agent.id,
        config_id=config.id,
        repeat_index=repeat_index,
        success=eval_result.returncode == 0,
        agent_exit_code=agent_result.returncode,
        eval_exit_code=eval_result.returncode,
        latency_sec=latency_sec,
        workspace=str(workspace),
        logs_dir=str(logs_dir),
        diff_path=str(diff_path),
        hook_events=hook_events,
    )
```

- [ ] **Step 4: Wire `agentlab run`**

Modify `src/agentlab/cli.py` so the `run` branch loads the experiment and task YAML files:

```python
    if args.command == "run":
        from .config import load_experiment, load_task
        from .runner import run_experiment

        experiment = load_experiment(args.experiment)
        task_map = {}
        for task_dir in experiment.tasks:
            task = load_task(Path(task_dir) / "task.yaml")
            task_map[task.id] = task
        run_experiment(experiment, task_map, Path("results") / experiment.id)
        return 0
```

- [ ] **Step 5: Run runner tests and full unit suite**

Run:

```bash
pytest tests/test_runner.py -q
pytest -q
```

Expected:

```text
1 passed
```

Then:

```text
all tests pass
```

- [ ] **Step 6: Commit**

```bash
git add src/agentlab/runner.py src/agentlab/cli.py tests/test_runner.py
git commit -m "Run local task experiments" -m "Constraint: The first runner must prove task x config x agent execution.
Rejected: Parallel execution in the first runner | sequential runs are easier to verify.
Confidence: medium
Scope-risk: moderate
Directive: Preserve run evidence under results before adding concurrency.
Tested: pytest tests/test_runner.py -q && pytest -q
Not-tested: Long-running real coding-agent invocations."
```

## Task 7: Reporting and `agentlab report`

**Files:**
- Create: `src/agentlab/report.py`
- Modify: `src/agentlab/cli.py`
- Create: `tests/test_report.py`

- [ ] **Step 1: Write failing report test**

Create `tests/test_report.py`:

```python
import json
from pathlib import Path

from agentlab.report import write_report


def test_write_report_summarizes_config_pass_rates(tmp_path: Path):
    runs = [
        {"task_id": "t1", "agent_id": "shell", "config_id": "baseline", "success": False, "latency_sec": 1.0, "estimated_cost_usd": None},
        {"task_id": "t1", "agent_id": "shell", "config_id": "rules_only", "success": True, "latency_sec": 2.0, "estimated_cost_usd": None},
    ]
    (tmp_path / "runs.jsonl").write_text("\n".join(json.dumps(run) for run in runs) + "\n", encoding="utf-8")

    write_report(tmp_path)

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert summary["configs"]["baseline"]["pass_rate"] == 0.0
    assert summary["configs"]["rules_only"]["pass_rate"] == 1.0
    assert "rules_only" in report
    assert "Cost-of-Pass unavailable" in report
```

- [ ] **Step 2: Run report test and verify it fails**

Run:

```bash
pytest tests/test_report.py -q
```

Expected:

```text
ModuleNotFoundError: No module named 'agentlab.report'
```

- [ ] **Step 3: Implement report aggregation**

Create `src/agentlab/report.py`:

```python
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any


def write_report(results_dir: str | Path) -> None:
    results_path = Path(results_dir)
    runs = _read_runs(results_path / "runs.jsonl")
    summary = _summarize(runs)
    (results_path / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (results_path / "report.md").write_text(_render_markdown(summary), encoding="utf-8")


def _read_runs(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _summarize(runs: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in runs:
        grouped[str(run["config_id"])].append(run)

    configs = {}
    for config_id, config_runs in grouped.items():
        successes = sum(1 for run in config_runs if run["success"])
        total = len(config_runs)
        known_costs = [run["estimated_cost_usd"] for run in config_runs if run.get("estimated_cost_usd") is not None]
        configs[config_id] = {
            "runs": total,
            "successes": successes,
            "pass_rate": successes / total if total else 0.0,
            "avg_latency_sec": sum(float(run["latency_sec"]) for run in config_runs) / total if total else 0.0,
            "cost_of_pass": (sum(float(cost) for cost in known_costs) / successes) if successes and len(known_costs) == total else None,
        }

    return {"configs": configs, "total_runs": len(runs)}


def _render_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# agentlab Report",
        "",
        "## Summary",
        "",
        "| Config | Runs | Successes | Pass Rate | Avg Latency | Cost-of-Pass | Recommendation |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for config_id, stats in sorted(summary["configs"].items()):
        cost = "Cost-of-Pass unavailable" if stats["cost_of_pass"] is None else f"${stats['cost_of_pass']:.4f}"
        recommendation = _recommend(stats)
        lines.append(
            f"| {config_id} | {stats['runs']} | {stats['successes']} | {stats['pass_rate']:.1%} | "
            f"{stats['avg_latency_sec']:.2f}s | {cost} | {recommendation} |"
        )
    lines.extend(
        [
            "",
            "## Uncertainty",
            "",
            "Small task sets are directional. Treat recommendations as inconclusive unless task count and repeats are sufficient for the decision being made.",
            "",
        ]
    )
    return "\n".join(lines)


def _recommend(stats: dict[str, Any]) -> str:
    if stats["runs"] < 5:
        return "inconclusive"
    if stats["pass_rate"] >= 0.8:
        return "keep"
    if stats["pass_rate"] <= 0.2:
        return "revise"
    return "selectively enable"
```

- [ ] **Step 4: Wire `agentlab report` and auto-report after `run`**

Modify `src/agentlab/cli.py`:

```python
    if args.command == "run":
        from .config import load_experiment, load_task
        from .report import write_report
        from .runner import run_experiment

        experiment = load_experiment(args.experiment)
        task_map = {}
        for task_dir in experiment.tasks:
            task = load_task(Path(task_dir) / "task.yaml")
            task_map[task.id] = task
        results_dir = run_experiment(experiment, task_map, Path("results") / experiment.id)
        write_report(results_dir)
        return 0

    if args.command == "report":
        from .report import write_report

        write_report(args.results_dir)
        return 0
```

- [ ] **Step 5: Run report tests and full unit suite**

Run:

```bash
pytest tests/test_report.py -q
pytest -q
```

Expected:

```text
1 passed
```

Then:

```text
all tests pass
```

- [ ] **Step 6: Commit**

```bash
git add src/agentlab/report.py src/agentlab/cli.py tests/test_report.py
git commit -m "Report experiment outcomes" -m "Constraint: MVP reporting must avoid fake cost precision.
Rejected: LLM judge scoring | deterministic run outcomes are the primary scorer.
Confidence: high
Scope-risk: narrow
Directive: Prefer inconclusive over overconfident recommendations on small samples.
Tested: pytest tests/test_report.py -q && pytest -q
Not-tested: Statistical confidence intervals."
```

## Task 8: Example Project and Smoke Test

**Files:**
- Modify: `.gitignore`
- Create: `examples/simple/repo/solve.sh`
- Create: `examples/simple/repo/app.txt`
- Create: `examples/simple/tasks/change-file/task.yaml`
- Create: `examples/simple/experiments/ablation.yaml`
- Create: `tests/test_example_smoke.py`
- Modify: `README.md`

- [ ] **Step 1: Write failing example smoke test**

Create `tests/test_example_smoke.py`:

```python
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
    subprocess.run(["git", "add", "."], cwd=example_repo, check=True, capture_output=True, text=True)
    subprocess.run(["git", "commit", "-m", "example base"], cwd=example_repo, check=True, capture_output=True, text=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=example_repo, text=True).strip()

    task_dir = example_work / "tasks" / "change-file"
    task_file = task_dir / "task.yaml"
    task_text = task_file.read_text(encoding="utf-8").replace("BASE_COMMIT", commit).replace("examples/simple/repo", str(example_repo))
    task_file.write_text(task_text, encoding="utf-8")

    experiment_file = example_work / "experiments" / "ablation.yaml"
    experiment_text = experiment_file.read_text(encoding="utf-8").replace("examples/simple/tasks/change-file", str(task_dir))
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
```

- [ ] **Step 2: Run example smoke test and verify it fails**

Run:

```bash
pytest tests/test_example_smoke.py -q
```

Expected:

```text
FileNotFoundError
```

- [ ] **Step 3: Add simple example files**

Create `examples/simple/repo/app.txt`:

```text
base
```

Create `examples/simple/repo/solve.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
printf 'changed\n' > app.txt
```

Create `examples/simple/tasks/change-file/task.yaml`:

```yaml
id: change-file
repo: examples/simple/repo
base_commit: BASE_COMMIT
instruction: Change app.txt so it contains the word changed.
eval_command: grep changed app.txt
timeout_sec: 60
metadata:
  task_type: smoke
  language: text
```

Create `examples/simple/experiments/ablation.yaml`:

```yaml
experiment:
  id: simple-ablation
agents:
  - id: shell
    adapter: shell
    command: bash solve.sh
tasks:
  include:
    - examples/simple/tasks/change-file
configs:
  baseline:
    rules: false
    hooks: false
execution:
  repeats: 1
  timeout_sec: 60
```

- [ ] **Step 4: Document the smoke run**

Modify `.gitignore` to include:

```gitignore
results/
```

Modify `README.md` to include:

````markdown
## Local Smoke Example

The first example uses the shell adapter so it can run without external coding-agent credentials.

```bash
pytest -q
python -m agentlab run examples/simple/experiments/ablation.yaml
```

Results are written under `results/simple-ablation/`.
````

- [ ] **Step 5: Run the example smoke test and full suite**

Run:

```bash
chmod +x examples/simple/repo/solve.sh
pytest tests/test_example_smoke.py -q
pytest -q
```

Expected:

```text
1 passed
```

Then:

```text
all tests pass
```

- [ ] **Step 6: Commit**

```bash
git add .gitignore examples README.md tests/test_example_smoke.py
git commit -m "Add a runnable shell adapter smoke example" -m "Constraint: Example must run without Codex or Claude credentials.
Rejected: Real agent example as the only smoke path | credentials would block local validation.
Confidence: high
Scope-risk: narrow
Directive: Keep examples deterministic and cheap.
Tested: chmod +x examples/simple/repo/solve.sh && pytest tests/test_example_smoke.py -q && pytest -q
Not-tested: Real Codex or Claude Code adapters."
```

## Task 9: Live Adapter Smoke Commands

**Files:**
- Create: `docs/superpowers/plans/live-adapter-smoke.md`
- Modify: `README.md`

- [ ] **Step 1: Add live smoke instructions**

Create `docs/superpowers/plans/live-adapter-smoke.md`:

````markdown
# Live Adapter Smoke Commands

These commands validate only local CLI availability and command construction. They are not part of the default test suite because they may require credentials and network access.

## Codex CLI

```bash
codex --version
codex exec --help | sed -n '1,80p'
```

Expected:

```text
codex-cli 0.138.0 or newer
Run Codex non-interactively
```

## Claude Code

```bash
claude --version
claude --help | sed -n '1,80p'
```

Expected:

```text
Claude Code
Claude Code - starts an interactive session by default, use -p/--print for non-interactive output
```
````

- [ ] **Step 2: Link live smoke instructions from README**

Add this section to `README.md`:

```markdown
## Live Adapter Checks

Codex CLI and Claude Code adapters are unit-tested by command construction. Credentialed live smoke checks are documented in `docs/superpowers/plans/live-adapter-smoke.md`.
```

- [ ] **Step 3: Run local verification**

Run:

```bash
pytest -q
codex --version
claude --version
```

Expected:

```text
all tests pass
codex-cli 0.138.0
2.1.169 (Claude Code)
```

- [ ] **Step 4: Commit**

```bash
git add README.md docs/superpowers/plans/live-adapter-smoke.md
git commit -m "Document live adapter smoke checks" -m "Constraint: Live coding-agent runs may require credentials and network access.
Rejected: Adding live adapter checks to pytest | would make the suite environment-dependent.
Confidence: high
Scope-risk: narrow
Directive: Keep unit tests deterministic and separate live smoke evidence.
Tested: pytest -q && codex --version && claude --version
Not-tested: Full live task solving by Codex or Claude Code."
```

## Final Verification

After all tasks are complete, run:

```bash
pytest -q
python -m agentlab matrix generate --features rules,hooks --output /tmp/agentlab-matrix.yaml
python -m agentlab run examples/simple/experiments/ablation.yaml
python -m agentlab report results/simple-ablation
git status -sb
```

Expected:

```text
all tests pass
/tmp/agentlab-matrix.yaml contains baseline, rules_only, hooks_only, full, full_minus_rules, full_minus_hooks
results/simple-ablation/runs.jsonl exists
results/simple-ablation/summary.json exists
results/simple-ablation/report.md exists
working tree clean except intentionally retained ignored results
```

## Self-Review

- Spec coverage: local task format, local runner, shell smoke adapter, Codex CLI adapter, Claude Code adapter, rules/hooks matrix, deterministic eval, `runs.jsonl`, `summary.json`, `report.md`, and conservative recommendations are covered.
- Exclusions preserved: MCP lifecycle, subagents, public leaderboard, HTML dashboard, hosted SaaS, PR import, and LLM judge primary scoring are not included.
- Type consistency: `Task`, `Agent`, `HarnessConfig`, `Experiment`, `ExecutionConfig`, `HookEvent`, and `RunResult` names are used consistently across tasks.
- Risk boundary: live Codex/Claude task solving is separated from deterministic unit tests and documented as smoke evidence.
