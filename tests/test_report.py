import json
from pathlib import Path

from agentlab.cli import main
from agentlab.report import write_report


def test_write_report_summarizes_config_pass_rates(tmp_path: Path):
    runs = [
        {
            "task_id": "t1",
            "agent_id": "shell",
            "config_id": "baseline",
            "success": False,
            "latency_sec": 1.0,
            "estimated_cost_usd": None,
        },
        {
            "task_id": "t1",
            "agent_id": "shell",
            "config_id": "rules_only",
            "success": True,
            "latency_sec": 2.0,
            "estimated_cost_usd": None,
        },
    ]
    (tmp_path / "runs.jsonl").write_text("\n".join(json.dumps(run) for run in runs) + "\n", encoding="utf-8")

    write_report(tmp_path)

    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert summary["configs"]["baseline"]["pass_rate"] == 0.0
    assert summary["configs"]["rules_only"]["pass_rate"] == 1.0
    assert "rules_only" in report
    assert "Cost-of-Pass unavailable" in report


def test_cli_report_writes_summary_and_markdown(tmp_path: Path):
    (tmp_path / "runs.jsonl").write_text(
        json.dumps(
            {
                "task_id": "t1",
                "agent_id": "shell",
                "config_id": "baseline",
                "success": True,
                "latency_sec": 1.0,
                "estimated_cost_usd": None,
            }
        )
        + "\n",
        encoding="utf-8",
    )

    assert main(["report", str(tmp_path)]) == 0

    assert (tmp_path / "summary.json").exists()
    assert (tmp_path / "report.md").exists()
