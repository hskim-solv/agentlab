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
    report_parser.add_argument("--check", action="store_true", help="verify saved reports without rewriting them")
    report_parser.add_argument("--reviews", type=Path, help="JSON review log bound to this runs.jsonl snapshot")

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
        try:
            configs = generate_matrix(features)
        except ValueError as exc:
            parser.error(str(exc))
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

    if args.command == "run":
        from .config import load_experiment, load_task
        from .report import write_report
        from .runner import TaskValidationError, run_experiment

        experiment = load_experiment(args.experiment)
        task_map = {}
        for task_dir in experiment.tasks:
            task = load_task(Path(task_dir) / "task.yaml")
            task_map[task.id] = task
        try:
            results_dir = run_experiment(experiment, task_map, Path("results") / experiment.id)
        except TaskValidationError as exc:
            parser.error(str(exc))
        write_report(results_dir)
        return 0

    if args.command == "report":
        from .report import check_report, write_report

        try:
            action = check_report if args.check else write_report
            action(args.results_dir, reviews=args.reviews)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
        return 0

    parser.error(f"command not wired yet: {args.command}")
    return 2
