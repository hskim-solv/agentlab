import json

from agentlab.report import write_report


def row(config, task, ok, repeat=0, agent="demo"):
    return {"agent_id": agent, "task_id": task, "config_id": config,
            "repeat_index": repeat, "success": ok, "latency_sec": 1}


def report(tmp_path, rows):
    source = tmp_path / "runs.jsonl"
    source.write_text("".join(json.dumps(r) + "\n" for r in rows))
    write_report(tmp_path)
    return json.loads((tmp_path / "summary.json").read_text())["paired_vs_baseline"]


def test_equal_rates_hide_regression(tmp_path):
    rows = [row("baseline", "a", True), row("hooks", "b", True),
            row("baseline", "b", False), row("hooks", "a", False)]
    for order in (rows, rows[::-1]):
        item = report(tmp_path, order)["hooks"]
        assert item["paired"] == 2
        assert item["gains"] == [{"task_id": "b", "agent_id": "demo", "repeat_index": 0}]
        assert item["regressions"] == [{"task_id": "a", "agent_id": "demo", "repeat_index": 0}]
        assert item["unpaired"] == item["ambiguous"] == 0
        assert "Regressions" in (tmp_path / "report.md").read_text()


def test_agents_and_repeats_must_match(tmp_path):
    rows = [row("baseline", "a", True), row("hooks", "a", True, 1),
            row("hooks", "a", False, agent="other")]
    stats = report(tmp_path, rows)["hooks"]
    assert stats["paired"] == 0 and stats["unpaired"] == 3


def test_duplicate_runs_have_no_last_writer(tmp_path):
    rows = [row("baseline", "a", True), row("hooks", "a", True), row("hooks", "a", False)]
    stats = report(tmp_path, rows)["hooks"]
    assert stats["paired"] == 0 and stats["ambiguous"] == 1
    assert stats["regressions"] == []


def test_missing_repeat_has_no_implicit_zero(tmp_path):
    base = row("baseline", "a", True)
    del base["repeat_index"]
    stats = report(tmp_path, [base, row("hooks", "a", False)])["hooks"]
    assert stats["invalid_rows"] == 1 and stats["paired"] == 0


def test_no_baseline_no_fabricated_comparison(tmp_path):
    assert report(tmp_path, [row("hooks", "a", True)]) == {}
