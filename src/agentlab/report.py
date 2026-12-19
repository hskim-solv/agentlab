from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any


def write_report(results_dir: str | Path) -> None:
    results_path = Path(results_dir)
    runs = _read_runs(results_path / "runs.jsonl")
    summary = _summarize(runs)
    (results_path / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (results_path / "report.md").write_text(_render_markdown(summary), encoding="utf-8")


def _read_runs(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _is_false_pass(run: dict[str, Any]) -> bool:
    """Eval command passed, but the separate acceptance check said the requirement was not met."""
    return bool(run["success"]) and run.get("requirement_met") is False


def _group_stats(group_runs: list[dict[str, Any]]) -> dict[str, Any]:
    successes = sum(1 for run in group_runs if run["success"])
    total = len(group_runs)
    known_costs = [run["estimated_cost_usd"] for run in group_runs if run.get("estimated_cost_usd") is not None]
    checked = [run for run in group_runs if run.get("requirement_met") is not None]
    requirements_met = sum(1 for run in checked if run["requirement_met"])
    return {
        "runs": total,
        "successes": successes,
        "pass_rate": successes / total if total else 0.0,
        "avg_latency_sec": sum(float(run["latency_sec"]) for run in group_runs) / total if total else 0.0,
        "cost_of_pass": (
            sum(float(cost) for cost in known_costs) / successes
            if successes and len(known_costs) == total
            else None
        ),
        "acceptance_runs": len(checked),
        "requirements_met": requirements_met,
        # Only reported when every run had an acceptance check; a partial rate would mix measured and unmeasured runs.
        "requirement_rate": requirements_met / total if total and len(checked) == total else None,
        "tests_pass_requirement_miss": sum(1 for run in group_runs if _is_false_pass(run)),
    }


def _summarize(runs: list[dict[str, Any]]) -> dict[str, Any]:
    by_config: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_agent_config: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for run in runs:
        by_config[str(run["config_id"])].append(run)
        by_agent_config[f"{run.get('agent_id', '?')}/{run['config_id']}"].append(run)

    return {
        "configs": {config_id: _group_stats(group) for config_id, group in by_config.items()},
        "agent_configs": {key: _group_stats(group) for key, group in by_agent_config.items()},
        "false_pass_runs": sorted(str(run.get("run_id", "?")) for run in runs if _is_false_pass(run)),
        "total_runs": len(runs),
    }


def _pct(value: float | None) -> str:
    return "not measured" if value is None else f"{value:.1%}"


def _render_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# agentlab Report",
        "",
        "## Summary",
        "",
        "| Config | Runs | Successes | Pass Rate | Requirement Rate | Avg Latency | Cost-of-Pass | Recommendation |",
        "|---|---:|---:|---:|---:|---:|---|---|",
    ]
    for config_id, stats in sorted(summary["configs"].items()):
        cost = "Cost-of-Pass unavailable" if stats["cost_of_pass"] is None else f"${stats['cost_of_pass']:.4f}"
        lines.append(
            f"| {config_id} | {stats['runs']} | {stats['successes']} | {stats['pass_rate']:.1%} | "
            f"{_pct(stats['requirement_rate'])} | {stats['avg_latency_sec']:.2f}s | {cost} | {_recommend(stats)} |"
        )

    if any(stats["acceptance_runs"] for stats in summary["configs"].values()):
        lines.extend(
            [
                "",
                "## Requirement Check",
                "",
                "Pass Rate comes from `eval_command`. Requirement Rate comes from the separate `acceptance_command`.",
                "When both exist, recommendations use Requirement Rate.",
                "",
                "| Agent/Config | Runs | Eval Pass | Requirement Met | Tests Pass, Requirement Missed |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for key, stats in sorted(summary["agent_configs"].items()):
            lines.append(
                f"| {key} | {stats['runs']} | {stats['successes']} | {stats['requirements_met']}/"
                f"{stats['acceptance_runs']} | {stats['tests_pass_requirement_miss']} |"
            )
        if summary["false_pass_runs"]:
            lines.extend(["", "Runs where tests passed but the requirement was missed:", ""])
            lines.extend(f"- `{run_id}`" for run_id in summary["false_pass_runs"])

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
    rate = stats["requirement_rate"] if stats["requirement_rate"] is not None else stats["pass_rate"]
    if rate >= 0.8:
        return "keep"
    if rate <= 0.2:
        return "revise"
    return "selectively enable"
