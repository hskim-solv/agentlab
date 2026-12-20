import hashlib
import json
from pathlib import Path

import pytest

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


@pytest.mark.parametrize("field", ["success", "requirement_met"])
def test_string_false_cannot_be_counted_as_a_pass(tmp_path: Path, field: str):
    row = {"config_id": "base", "success": True, "latency_sec": 0.25, field: "false"}
    (tmp_path / "runs.jsonl").write_text((json.dumps(row) + "\n") * 5, encoding="utf-8")
    with pytest.raises(ValueError, match=field):
        write_report(tmp_path)
    assert not (tmp_path / "summary.json").exists()


def test_reviews_distinguish_empty_from_missing_and_reject_bad_links(tmp_path: Path, capsys):
    row = {"run_id": "r", "config_id": "base", "success": True, "latency_sec": 0.25}
    runs = tmp_path / "runs.jsonl"
    runs.write_text(json.dumps(row) + "\n", encoding="utf-8")
    ledger = tmp_path / "reviews.json"
    digest = hashlib.sha256(runs.read_bytes()).hexdigest()
    args = ["report", str(tmp_path), "--reviews", str(ledger)]
    valid = {"runs_sha256": digest, "events": []}
    ledger.write_text(json.dumps(valid), encoding="utf-8")
    assert main(args) == 0
    summary = tmp_path / "summary.json"
    report = tmp_path / "report.md"
    assert json.loads(summary.read_text(encoding="utf-8"))["reviews"] == valid
    assert "Recorded interventions · 0" in report.read_text(encoding="utf-8")
    snapshot = summary.read_bytes(), report.read_bytes()

    event = {"run_id": "r", "actor": "human", "action": "request_fix"}
    for invalid in [
        {**valid, "runs_sha256": hashlib.sha256(b"different batch").hexdigest()},
        {**valid, "events": {}},
        {**valid, "notes": "unstructured"},
        {**valid, "events": [event, event]},
        {**valid, "events": [dict(event, run_id="unknown")]},
        {**valid, "events": [dict(event, actor="inferred")]},
        {**valid, "events": [dict(event, action="approve")]},
        {**valid, "events": [dict(event, notes="unstructured")]},
    ]:
        ledger.write_text(json.dumps(invalid), encoding="utf-8")
        with pytest.raises(SystemExit) as error:
            main(args)
        assert error.value.code == 2
        assert "review" in capsys.readouterr().err
        assert (summary.read_bytes(), report.read_bytes()) == snapshot

    runs.write_bytes(runs.read_bytes() * 2)
    ambiguous = {"runs_sha256": hashlib.sha256(runs.read_bytes()).hexdigest(), "events": [event]}
    ledger.write_text(json.dumps(ambiguous), encoding="utf-8")
    with pytest.raises(ValueError, match="unique"):
        write_report(tmp_path, reviews=ledger)
