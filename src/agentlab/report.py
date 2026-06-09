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
            "cost_of_pass": (
                sum(float(cost) for cost in known_costs) / successes
                if successes and len(known_costs) == total
                else None
            ),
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
