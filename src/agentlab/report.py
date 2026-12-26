from __future__ import annotations

import hashlib
import json
import math
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from .models import COMMAND_NOT_RUN_EXIT_CODES


def write_report(results_dir: str | Path, *, reviews: str | Path | None = None) -> None:
    directory = Path(results_dir)
    _publish_report(directory, _build_summary(directory, reviews))


def _output_version(path: Path) -> tuple[int, int, int, int, int]:
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _unique_keys(pairs: list[tuple[str, Any]], source: str) -> dict[str, Any]:
    # A last-value-wins decoder can hide conflicting results at any depth.
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key in {source}")
        result[key] = value
    return result


def check_report(results_dir: str | Path, *, reviews: str | Path | None = None) -> None:
    """Check both outputs against one input snapshot without rewriting either."""
    directory = Path(results_dir)
    expected = _build_summary(directory, reviews)
    summary, markdown = directory / "summary.json", directory / "report.md"
    versions = {path: _output_version(path) for path in (summary, markdown)}
    # Python equality conflates true, 1 and 1.0. Ignore formatting, not JSON types.
    saved = _load_json(summary.read_bytes(), "summary.json")
    if json.dumps(saved, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("summary.json does not match the report inputs")
    if markdown.read_text(encoding="utf-8") != _render_markdown(expected):
        raise ValueError("report.md does not match the report inputs")
    # A writer can advance the inputs while we read the pair. This is not a lock.
    sources = [(directory / "runs.jsonl", expected["runs_sha256"])]
    if reviews is not None:
        sources.append((Path(reviews), expected["reviews_sha256"]))
    for source, digest in sources:
        if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            raise ValueError(f"{source.name} changed during report verification")
    for path, version in versions.items():
        if _output_version(path) != version:
            raise ValueError(f"{path.name} changed during report verification")


def _load_json(raw: bytes, source: str) -> Any:
    return json.loads(
        raw,
        parse_float=lambda token: _report_float(token, source),
        object_pairs_hook=lambda pairs: _unique_keys(pairs, source),
    )


def _report_float(token: str, source: str) -> float:
    value = float(token)
    # Inspect the significand only. Exponent digits in 0e-400 do not imply a cost.
    if value == 0 and token.lower().partition("e")[0].strip("-0."):
        raise ValueError(f"{source} numeric underflow")
    return value


def _build_summary(results_path: Path, reviews: str | Path | None) -> dict[str, Any]:
    raw = (results_path / "runs.jsonl").read_bytes()
    runs = [
        _load_json(line, "runs.jsonl")
        for line in raw.splitlines() if line.strip()
    ]
    summary = _summarize(runs)
    summary["runs_sha256"] = hashlib.sha256(raw).hexdigest()
    # Review decisions annotate a particular snapshot. They never change its verdicts.
    if reviews is None:
        summary["reviews"] = None
        summary["reviews_sha256"] = None
    else:
        review_bytes = Path(reviews).read_bytes()
        summary["reviews"] = _parse_reviews(review_bytes, raw, runs)
        summary["reviews_sha256"] = hashlib.sha256(review_bytes).hexdigest()
    return summary


def _publish_report(directory: Path, summary: dict[str, Any]) -> None:
    """Stage both files and roll back a failed second rename for a single writer.

    The pair is not an atomic snapshot for concurrent readers or process crashes.
    """
    target = directory / "summary.json"
    with TemporaryDirectory(dir=directory) as temp:
        staged = Path(temp)
        data = staged / target.name
        markdown = staged / "report.md"
        data.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        markdown.write_text(_render_markdown(summary), encoding="utf-8")
        backup = staged / "previous.json"
        had_summary = target.exists() or target.is_symlink()
        if had_summary:
            shutil.copy2(target, backup, follow_symlinks=False)
        data.replace(target)
        try:
            markdown.replace(directory / markdown.name)
        except OSError:
            if had_summary:
                backup.replace(target)
            else:
                target.unlink()
            raise


def _parse_reviews(review_bytes: bytes, raw: bytes, runs: list[dict[str, Any]]) -> dict[str, Any]:
    log = json.loads(review_bytes.decode("utf-8"), object_pairs_hook=lambda pairs: _unique_keys(pairs, "reviews"))
    if not isinstance(log, dict) or set(log) != {"runs_sha256", "events"} or not isinstance(log["events"], list):
        raise ValueError("reviews must contain runs_sha256 and an events list")
    if log["runs_sha256"] != hashlib.sha256(raw).hexdigest():
        raise ValueError("reviews do not match this runs.jsonl snapshot")

    counts = Counter(run.get("run_id") for run in runs)
    seen = set()
    for index, event in enumerate(log["events"]):
        if not isinstance(event, dict) or set(event) != {"run_id", "actor", "action"}:
            raise ValueError(f"review {index} must contain only run_id, actor and action")
        run_id, actor, action = event["run_id"], event["actor"], event["action"]
        if not isinstance(run_id, str) or not run_id.strip() or counts[run_id] != 1:
            raise ValueError(f"review {index} must reference a unique run_id")
        if actor not in ("human", "ai") or action not in ("add_check", "request_fix", "rerun"):
            raise ValueError(f"review {index} has an invalid actor or action")
        key = (run_id, actor, action)
        if key in seen:
            raise ValueError(f"duplicate review at index {index}")
        seen.add(key)
    return log


def _is_false_pass(run: dict[str, Any]) -> bool:
    """Eval command passed, but the separate acceptance check said the requirement was not met."""
    return bool(run["success"]) and run.get("requirement_met") is False


def _group_stats(group_runs: list[dict[str, Any]]) -> dict[str, Any]:
    successes = sum(1 for run in group_runs if run["success"])
    total = len(group_runs)
    known_costs = [run["estimated_cost_usd"] for run in group_runs if run.get("estimated_cost_usd") is not None]
    # Validate even when a missing cost or zero successes will hide the metric.
    try:
        total_cost = sum(float(cost) for cost in known_costs)
    except OverflowError as exc:
        raise ValueError("expected finite cost") from exc
    if not math.isfinite(total_cost):
        raise ValueError("expected finite cost after aggregation")
    cost_of_pass = total_cost / successes if successes and len(known_costs) == total else None
    if total_cost > 0 and cost_of_pass == 0:
        raise ValueError("cost_of_pass underflow")
    checked = [run for run in group_runs if run.get("requirement_met") is not None]
    requirements_met = sum(1 for run in checked if run["requirement_met"])
    avg_latency = sum(float(run["latency_sec"]) for run in group_runs) / total if total else 0.0
    if not math.isfinite(avg_latency):
        raise ValueError("expected finite latency after aggregation")
    stats = {
        "runs": total,
        "successes": successes,
        "pass_rate": successes / total if total else 0.0,
        "avg_latency_sec": avg_latency,
        "cost_of_pass": cost_of_pass,
        "acceptance_runs": len(checked),
        "unavailable_checks": [
            {"run_id": str(run.get("run_id", "?")), "exit_code": run["acceptance_exit_code"]}
            for run in group_runs if run.get("acceptance_exit_code") in COMMAND_NOT_RUN_EXIT_CODES
        ],
        "unchecked_run_ids": sorted(
            str(run.get("run_id", "?")) for run in group_runs if run.get("requirement_met") is None
        ),
        "requirements_met": requirements_met,
        # Only reported when every run had an acceptance check; a partial rate would mix measured and unmeasured runs.
        "requirement_rate": requirements_met / total if total and len(checked) == total else None,
        "tests_pass_requirement_miss": sum(1 for run in group_runs if _is_false_pass(run)),
    }
    stats["recommendation"] = _recommend(stats)
    return stats


def _summarize(runs: list[dict[str, Any]]) -> dict[str, Any]:
    by_config: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_agent_config: dict[str, list[dict[str, Any]]] = defaultdict(list)
    group_ids: dict[str, tuple[str | None, str]] = {}
    seen_ids: set[str] = set()
    normalized = []
    for index, run in enumerate(runs):
        if not isinstance(run, dict) or not isinstance(run.get("success"), bool):
            raise ValueError(f"run {index} needs a boolean success value")
        if run.get("requirement_met") is not None and not isinstance(run["requirement_met"], bool):
            raise ValueError(f"run {index} needs a boolean or null requirement_met value")
        latency = run.get("latency_sec")
        if type(latency) not in (int, float):
            raise ValueError(f"run {index} needs a numeric latency_sec")
        if not 0 <= latency <= sys.float_info.max:
            raise ValueError(f"run {index} needs a nonnegative finite latency_sec")
        cost = run.get("estimated_cost_usd")
        if cost is not None and type(cost) not in (int, float):
            raise ValueError(f"run {index} needs a numeric or null estimated_cost_usd")
        if cost is not None and cost < 0:
            raise ValueError(f"run {index} needs a nonnegative estimated_cost_usd (finite cost)")
        if "run_id" in run:
            run_id = run["run_id"]
            if not isinstance(run_id, str) or not run_id or run_id.strip() != run_id:
                raise ValueError(f"run {index} needs a nonempty run_id without surrounding whitespace")
            if run_id in seen_ids:
                raise ValueError(f"duplicate run_id at row {index}: expected unique identifiers")
            seen_ids.add(run_id)
        code = run.get("acceptance_exit_code")
        if code is not None and type(code) is not int:
            raise ValueError(f"run {index} needs an integer or null acceptance_exit_code")
        if code in COMMAND_NOT_RUN_EXIT_CODES:
            # Earlier logs recorded unavailable checks as failed. Preserve the input snapshot.
            run = {**run, "requirement_met": None}
        normalized.append(run)
        agent, config = run.get("agent_id", "?"), run.get("config_id")
        for field, value in (("agent_id", agent), ("config_id", config)):
            if not isinstance(value, str) or not value or value.strip() != value:
                raise ValueError(f"run {index} needs a nonempty, trimmed string {field}")
            # Markdown splits on pipes and collapses whitespace in table cells.
            if "|" in value or " ".join(value.split()) != value:
                raise ValueError(f"run {index} has an ambiguous table label in {field}")
        key = f"{agent}/{config}"
        # A missing agent displays as "?" but must not merge with a literal "?".
        identity = (run.get("agent_id"), config)
        if group_ids.setdefault(key, identity) != identity:
            raise ValueError(f"ambiguous agent/config key at row {index}")
        by_config[config].append(run)
        by_agent_config[key].append(run)

    # Legacy logs omit IDs altogether. Mixing formats would bypass replay checks.
    if seen_ids and len(seen_ids) != len(runs):
        raise ValueError("run_id must be present on every row or omitted throughout a legacy log")

    return {
        "configs": {config_id: _group_stats(group) for config_id, group in by_config.items()},
        "agent_configs": {key: _group_stats(group) for key, group in by_agent_config.items()},
        "false_pass_runs": sorted(str(run.get("run_id", "?")) for run in normalized if _is_false_pass(run)),
        "total_runs": len(runs),
    }


def _requirement_rate(stats: dict[str, Any]) -> str:
    if _partial_coverage(stats):
        return f"partial ({stats['acceptance_runs']}/{stats['runs']} checked)"
    return "not measured" if stats["requirement_rate"] is None else f"{stats['requirement_rate']:.1%}"


def _render_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# agentlab Report", "",
        f"Source `runs.jsonl` SHA-256: `{summary['runs_sha256']}`", "",
        "## Summary", "",
    ]
    configs = sorted(summary["configs"].items())
    for config_id, stats in configs:
        if _partial_coverage(stats):
            lines.append(
                f"**{config_id}** is inconclusive. Only {stats['acceptance_runs']} of {stats['runs']} runs "
                "had an acceptance check."
            )
            lines.append("")
    lines.extend(
        [
            "| Config | Runs | Successes | Pass Rate | Requirement Rate | Avg Latency | Cost-of-Pass | Recommendation |",
            "|---|---:|---:|---:|---:|---:|---|---|",
        ]
    )
    for config_id, stats in configs:
        value = stats["cost_of_pass"]
        cost = "Cost-of-Pass unavailable" if value is None else f"${value:.4f}"
        if value and cost == "$0.0000":
            cost = f"${value}"
        lines.append(
            f"| {config_id} | {stats['runs']} | {stats['successes']} | {stats['pass_rate']:.1%} | "
            f"{_requirement_rate(stats)} | {stats['avg_latency_sec']:.2f}s | {cost} | {stats['recommendation']} |"
        )

    if any(stats["acceptance_runs"] or stats["unavailable_checks"] for _, stats in configs):
        lines.extend(
            [
                "",
                "## Requirement Check",
                "",
                "Pass Rate comes from `eval_command`. Requirement Rate comes from the separate `acceptance_command`.",
                "Recommendations use Requirement Rate with full coverage and Pass Rate when no checks were configured. "
                "Partial coverage or unavailable checks are inconclusive.",
                "",
                "| Agent/Config | Runs | Eval Pass | Requirement Met | Tests Pass, Requirement Missed |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for key, stats in sorted(summary["agent_configs"].items()):
            met = (
                f"{stats['requirements_met']}/{stats['acceptance_runs']}"
                if stats["acceptance_runs"] else "not measured"
            )
            lines.append(
                f"| {key} | {stats['runs']} | {stats['successes']} | {met} | {stats['tests_pass_requirement_miss']} |"
            )
        for config_id, stats in configs:
            unavailable = stats["unavailable_checks"]
            if unavailable:
                lines.extend(["", f"Restore and rerun unavailable checks for **{config_id}**.", ""])
                lines.extend(f"- `{item['run_id']}` (exit {item['exit_code']})" for item in unavailable)
            missing = set(stats["unchecked_run_ids"]) - {item["run_id"] for item in unavailable}
            if missing and (_partial_coverage(stats) or unavailable):
                lines.extend(["", f"Add independent checks for these **{config_id}** runs before deciding.", ""])
                lines.extend(f"- `{run_id}`" for run_id in sorted(missing))
        if summary["false_pass_runs"]:
            lines.extend(["", "Runs where tests passed but the requirement was missed:", ""])
            lines.extend(f"- `{run_id}`" for run_id in summary["false_pass_runs"])

    reviews = summary["reviews"]
    lines.extend(["", "## Review log", ""])
    if reviews is None:
        lines.append("Interventions not recorded. Missing checks do not imply reviewer activity.")
    else:
        lines.append(f"Review log SHA-256: `{summary['reviews_sha256']}`")
        lines.append("")
        lines.append(f"Recorded interventions · {len(reviews['events'])} (self-reported, no verdict changes)")
        lines.append("")
        for event in reviews["events"]:
            lines.append(f"- `{event['run_id']}` · {event['actor']} · `{event['action']}`")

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


def _partial_coverage(stats: dict[str, Any]) -> bool:
    return 0 < stats["acceptance_runs"] < stats["runs"]


def _recommend(stats: dict[str, Any]) -> str:
    if stats["runs"] < 5 or stats["unavailable_checks"] or _partial_coverage(stats):
        return "inconclusive"
    rate = stats["requirement_rate"] if stats["requirement_rate"] is not None else stats["pass_rate"]
    if rate >= 0.8:
        return "keep"
    if rate <= 0.2:
        return "revise"
    return "selectively enable"
