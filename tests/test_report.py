import hashlib
import json
import os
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


@pytest.mark.parametrize("bad_id", [None, "", " \t", 0, [], " r", "r "])
def test_run_identity_rejects_invalid_explicit_id(tmp_path, bad_id):
    row = {"config_id": "base", "success": True, "latency_sec": 1, "run_id": bad_id}
    (tmp_path / "runs.jsonl").write_text(json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError, match="run_id"):
        write_report(tmp_path)
    assert not (tmp_path / "summary.json").exists()


@pytest.mark.parametrize("missing_first", [True, False])
def test_run_identity_cannot_mix_legacy_and_identified_rows(tmp_path, missing_first):
    legacy = {"config_id": "base", "success": True, "latency_sec": 1}
    rows = [legacy, dict(legacy, run_id="r")]
    if not missing_first:
        rows.reverse()
    (tmp_path / "runs.jsonl").write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")
    with pytest.raises(ValueError, match="run_id"):
        write_report(tmp_path)


def test_run_identity_failed_refresh_keeps_previous_input_digest(tmp_path):
    runs = tmp_path / "runs.jsonl"
    row = {"config_id": "base", "success": True, "latency_sec": 1, "run_id": "r"}
    runs.write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    digest = hashlib.sha256(runs.read_bytes()).hexdigest()
    outputs = [tmp_path / "summary.json", tmp_path / "report.md"]
    previous = [path.read_bytes() for path in outputs]
    runs.write_bytes(runs.read_bytes() * 2)
    with pytest.raises(ValueError, match="duplicate run_id"):
        write_report(tmp_path)
    assert [path.read_bytes() for path in outputs] == previous
    assert digest != hashlib.sha256(runs.read_bytes()).hexdigest()
    assert json.loads(previous[0])["runs_sha256"] == digest
    assert digest in previous[1].decode()


def test_review_source_changes_without_changing_runs_or_scores(tmp_path):
    raw = b'{"run_id":"r","config_id":"c","success":true,"latency_sec":1}\n'
    (tmp_path / "runs.jsonl").write_bytes(raw)
    ledger = tmp_path / "reviews.json"
    digest = hashlib.sha256(raw).hexdigest()
    snapshots = []
    for actor in ["human", "ai"]:
        event = {"run_id": "r", "actor": actor, "action": "rerun"}
        data = json.dumps({"runs_sha256": digest, "events": [event]}).encode() + b"\n"
        ledger.write_bytes(data)
        write_report(tmp_path, reviews=ledger)
        summary = json.loads((tmp_path / "summary.json").read_bytes())
        snapshots.append(summary)
        assert summary["runs_sha256"] == digest
        assert summary["reviews_sha256"] == hashlib.sha256(data).hexdigest()
        assert summary["reviews_sha256"] in (tmp_path / "report.md").read_text()
    assert snapshots[0]["configs"] == snapshots[1]["configs"]
    assert snapshots[0]["reviews_sha256"] != snapshots[1]["reviews_sha256"]


def test_review_source_empty_then_absent(tmp_path):
    (tmp_path / "runs.jsonl").write_bytes(b"")
    ledger = tmp_path / "reviews.json"
    ledger.write_text(json.dumps({"runs_sha256": hashlib.sha256(b"").hexdigest(), "events": []}))
    write_report(tmp_path, reviews=ledger)
    fingerprint = hashlib.sha256(ledger.read_bytes()).hexdigest()
    assert fingerprint in (tmp_path / "report.md").read_text()
    write_report(tmp_path)
    assert json.loads((tmp_path / "summary.json").read_bytes())["reviews_sha256"] is None
    assert fingerprint not in (tmp_path / "report.md").read_text()


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("failure", ["write", "replace"])
def test_report_pair_recovers_from_markdown_failure(tmp_path, monkeypatch, existing, failure):
    runs = tmp_path / "runs.jsonl"
    row = {"config_id": "base", "success": True, "latency_sec": 1}
    runs.write_text(json.dumps(row), encoding="utf-8")
    if existing:
        write_report(tmp_path)
    outputs = [tmp_path / "summary.json", tmp_path / "report.md"]
    before = [p.read_bytes() if p.exists() else None for p in outputs]
    runs.write_text(json.dumps(dict(row, success=False)), encoding="utf-8")
    write, replace = Path.write_text, Path.replace

    def fail_write(path, *args, **kwargs):
        if path.name == "report.md":
            raise OSError("injected markdown failure")
        return write(path, *args, **kwargs)

    def fail_replace(path, target):
        if target == outputs[1]:
            raise OSError("injected markdown failure")
        return replace(path, target)

    with monkeypatch.context() as patch:
        if failure == "write":
            patch.setattr(Path, "write_text", fail_write)
        else:
            patch.setattr(Path, "replace", fail_replace)
        with pytest.raises(OSError, match="injected markdown failure"):
            write_report(tmp_path)
    assert [p.read_bytes() if p.exists() else None for p in outputs] == before
    assert set(tmp_path.iterdir()) == ({runs, *outputs} if existing else {runs})
    write_report(tmp_path)
    digest = hashlib.sha256(runs.read_bytes()).hexdigest()
    assert all(digest in p.read_text(encoding="utf-8") for p in outputs)


@pytest.mark.parametrize("mismatch", ["runs", "reviews", "corrupt", "missing", "current"])
def test_check_saved_pair(tmp_path, mismatch, capsys):
    raw = b'{"run_id":"r","config_id":"c","success":true,"latency_sec":1}\n'
    runs = tmp_path / "runs.jsonl"
    md = tmp_path / "report.md"
    summary = tmp_path / "summary.json"
    runs.write_bytes(raw)
    write_report(tmp_path)
    previous = md.read_bytes()
    args = ["report", str(tmp_path), "--check"]
    if mismatch == "runs":
        runs.write_bytes(raw + b"\n")
        write_report(tmp_path)
        md.write_bytes(previous)
    elif mismatch == "reviews":
        ledger = tmp_path / "reviews.json"
        ledger.write_text(json.dumps({"runs_sha256": hashlib.sha256(raw).hexdigest(), "events": []}))
        write_report(tmp_path, reviews=ledger)
        args.extend(["--reviews", str(ledger)])
        md.write_bytes(previous)
    elif mismatch == "corrupt":
        summary.write_text("{}")
    elif mismatch == "missing":
        md.unlink()

    def snapshot():
        return {p.name: p.read_bytes() for p in tmp_path.iterdir()}

    before = snapshot()
    if mismatch == "current":
        assert main(args) == 0
    else:
        with pytest.raises(SystemExit) as exc:
            main(args)
        assert exc.value.code == 2
        assert ("summary.json" if mismatch == "corrupt" else "report.md") in capsys.readouterr().err
    assert snapshot() == before


@pytest.mark.parametrize("changed", ["runs.jsonl", "reviews.json"])
def test_check_detects_input_drift_during_read(tmp_path, monkeypatch, capsys, changed):
    runs = tmp_path / "runs.jsonl"
    runs.write_bytes(b'{"run_id":"r","config_id":"c","success":true,"latency_sec":1}\n')
    reviews = tmp_path / "reviews.json"
    reviews.write_text(json.dumps({"runs_sha256": hashlib.sha256(runs.read_bytes()).hexdigest(), "events": []}))
    write_report(tmp_path, reviews=reviews)
    target = tmp_path / changed
    original = target.read_bytes()
    read_text = Path.read_text

    def concurrent_edit(path, *args, **kwargs):
        result = read_text(path, *args, **kwargs)
        if path == tmp_path / "report.md":
            # Change the input generation after both outputs have been read.
            target.write_bytes(original + b"\n")
        return result

    monkeypatch.setattr(Path, "read_text", concurrent_edit)
    with pytest.raises(SystemExit) as error:
        main(["report", str(tmp_path), "--reviews", str(reviews), "--check"])
    assert error.value.code == 2
    assert "changed during" in capsys.readouterr().err
    assert target.read_bytes() == original + b"\n"


@pytest.mark.parametrize("filename", ["summary.json", "report.md"])
def test_check_rejects_replaced_output(tmp_path, monkeypatch, capsys, filename):
    runs = tmp_path / "runs.jsonl"
    runs.write_bytes(b'{"run_id":"r","config_id":"c","success":true,"latency_sec":1}\n')
    write_report(tmp_path)
    output = tmp_path / filename
    new_copy = tmp_path / "replacement"
    # Same byte count and timestamps, different contents and file identity.
    original = output.stat()
    replacement = b"!" * original.st_size
    new_copy.write_bytes(replacement)
    os.utime(new_copy, ns=(original.st_atime_ns, original.st_mtime_ns))
    read_bytes = Path.read_bytes
    reads = 0

    def concurrent_publish(path):
        nonlocal reads
        if path == runs:
            reads += 1
            if reads == 2:
                new_copy.replace(output)
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", concurrent_publish)
    with pytest.raises(SystemExit) as error:
        main(["report", str(tmp_path), "--check"])
    assert error.value.code == 2
    assert filename + " changed during" in capsys.readouterr().err
    assert output.read_bytes() == replacement


@pytest.mark.parametrize("value", [True, 1.0])
def test_check_rejects_changed_summary_types(tmp_path, value, capsys):
    (tmp_path / "runs.jsonl").write_text(
        '{"config_id":"c","success":true,"latency_sec":1}\n', encoding="utf-8"
    )
    write_report(tmp_path)
    path = tmp_path / "summary.json"
    data = json.loads(path.read_bytes())
    assert type(data["total_runs"]) is int and data["total_runs"] == value
    data["total_runs"] = value
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main(["report", str(tmp_path), "--check"])
    assert exc.value.code == 2
    assert "summary.json" in capsys.readouterr().err


@pytest.mark.parametrize("key", ["total_runs", "configs"])
def test_check_rejects_duplicate_summary_keys(tmp_path, key, capsys):
    (tmp_path / "runs.jsonl").write_text(
        '{"config_id":"c","success":true,"latency_sec":1}\n', encoding="utf-8"
    )
    write_report(tmp_path)
    path = tmp_path / "summary.json"
    saved = path.read_text(encoding="utf-8")
    if key == "configs":
        # A duplicated nested key must be detected even when values agree.
        target = json.loads(saved)["configs"]["c"]
        bad = saved.replace('"configs": {', '"configs": {"c": ' + json.dumps(target) + ',', 1)
    else:
        bad = '{"total_runs": 99,' + saved[1:]
    assert bad != saved and json.loads(bad) == json.loads(saved)
    path.write_text(bad, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main(["report", str(tmp_path), "--check"])
    assert exc.value.code == 2
    assert "duplicate key in summary.json" in capsys.readouterr().err
    assert path.read_text(encoding="utf-8") == bad


@pytest.mark.parametrize("source", ["runs.jsonl", "reviews"])
def test_ambiguous_report_inputs_never_published(tmp_path, source):
    row = '{"run_id":"r","config_id":"c","success":true,"latency_sec":1}'
    if source == "runs.jsonl":
        row = row.replace('"success":true', '"success":false,"success":true')
    raw = (row + "\n").encode()
    (tmp_path / "runs.jsonl").write_bytes(raw)
    reviews = tmp_path / "reviews.json"
    event = '{"run_id":"r","actor":"human","action":"rerun"}'
    if source == "reviews":
        event = event.replace('"human"', '"ai","actor":"human"')
    # An ordinary parser silently overwrites the first verdict or reviewer.
    assert json.loads(row)["success"] is True
    assert json.loads(event)["actor"] == "human"
    reviews.write_text(
        '{"runs_sha256":"' + hashlib.sha256(raw).hexdigest() + '","events":[' + event + ']}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate key in " + source):
        write_report(tmp_path, reviews=reviews)
    assert not (tmp_path / "summary.json").exists()
    assert not (tmp_path / "report.md").exists()


@pytest.mark.parametrize("values", [["NaN"], ["Infinity"], ["-Infinity"], ["1e999"], ["1e308", "1e308"]])
def test_nonfinite_latency_preserves_published_pair(tmp_path, values):
    path = tmp_path / "runs.jsonl"
    row = '{"config_id":"c","success":true,"latency_sec":%s}\n'
    path.write_text(row % "0.1", encoding="utf-8")
    write_report(tmp_path)
    previous = {p: p.read_bytes() for p in (tmp_path / "summary.json", tmp_path / "report.md")}
    path.write_text("".join(row % value for value in values), encoding="utf-8")
    with pytest.raises(ValueError, match="finite latency"):
        write_report(tmp_path)
    for p, data in previous.items():
        assert p.read_bytes() == data


@pytest.mark.parametrize(
    "values,success",
    [
        (["NaN"], True),
        (["Infinity"], True),
        (["-Infinity"], True),
        (["1e999", "null"], True),
        (["NaN"], False),
        (["1e308", "1e308"], True),
        (["9" * 400], True),
    ],
)
def test_cost_guard_rejects_nonfinite_values_before_publication(tmp_path, values, success):
    path = tmp_path / "runs.jsonl"
    row = '{"config_id":"c","latency_sec":1,"success":%s,"estimated_cost_usd":%s}\n'
    path.write_text(row % ("true", "1.25"), encoding="utf-8")
    write_report(tmp_path)
    previous = {p: p.read_bytes() for p in (tmp_path / "summary.json", tmp_path / "report.md")}
    path.write_text("".join(row % (json.dumps(success), value) for value in values), encoding="utf-8")
    with pytest.raises(ValueError, match="finite cost"):
        write_report(tmp_path)
    for p, data in previous.items():
        assert p.read_bytes() == data


@pytest.mark.parametrize(
    "costs,successes,expected",
    [([0.25, 0.75], [True, False], 1.0), ([None, 1], [True, True], None), ([0], [False], None)],
)
def test_cost_guard_keeps_valid_cost_of_pass(tmp_path, costs, successes, expected):
    rows = [
        dict(config_id="c", latency_sec=1, success=ok, estimated_cost_usd=cost)
        for cost, ok in zip(costs, successes)
    ]
    (tmp_path / "runs.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    write_report(tmp_path)
    data = json.loads((tmp_path / "summary.json").read_bytes())
    assert data["configs"]["c"]["cost_of_pass"] == expected


@pytest.mark.parametrize("bad_cost", [True, False, "0.25", "", [], {}])
@pytest.mark.parametrize("success,other", [(True, 0), (False, None)])
def test_cost_type_rejects_non_numbers_even_for_hidden_costs(tmp_path, bad_cost, success, other):
    path = tmp_path / "runs.jsonl"
    row = dict(config_id="c", latency_sec=1, success=success, estimated_cost_usd=other)
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    previous = {p: p.read_bytes() for p in (tmp_path / "summary.json", tmp_path / "report.md")}
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({**row, "estimated_cost_usd": bad_cost}) + "\n")

    with pytest.raises(ValueError, match="run 1 needs a numeric or null estimated_cost_usd"):
        write_report(tmp_path)
    for p, data in previous.items():
        assert p.read_bytes() == data


@pytest.mark.parametrize("latency", [True, False, "0.5", "", None, [], {}, "missing"])
def test_latency_type_preserves_published_reports(tmp_path, latency):
    path = tmp_path / "runs.jsonl"
    row = dict(config_id="c", success=True, latency_sec=0.25)
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    previous = {p: p.read_bytes() for p in (tmp_path / "summary.json", tmp_path / "report.md")}
    invalid = dict(config_id="d", success=False)
    if latency != "missing":
        invalid["latency_sec"] = latency
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(invalid) + "\n")

    with pytest.raises(ValueError, match="run 1 needs a numeric latency_sec"):
        write_report(tmp_path)
    for p, data in previous.items():
        assert p.read_bytes() == data


@pytest.mark.parametrize("latency", [-1, -0.125, 10**400])
def test_latency_range_preserves_published_pair(tmp_path, latency):
    path = tmp_path / "runs.jsonl"
    row = dict(config_id="c", success=True, latency_sec=1)
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    previous = {p: p.read_bytes() for p in (tmp_path / "summary.json", tmp_path / "report.md")}
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({**row, "latency_sec": latency}) + "\n")

    with pytest.raises(ValueError, match="run 1 needs a nonnegative finite latency"):
        write_report(tmp_path)
    for p, data in previous.items():
        assert p.read_bytes() == data


def test_latency_range_accepts_zero(tmp_path):
    row = dict(config_id="c", success=True, latency_sec=0)
    (tmp_path / "runs.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    summary = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert summary["configs"]["c"]["avg_latency_sec"] == 0


@pytest.mark.parametrize("first,success", [(1, True), (None, True), (0, False)])
def test_negative_estimate_cannot_cancel_or_hide(tmp_path, first, success):
    path = tmp_path / "runs.jsonl"
    row = dict(config_id="c", success=success, latency_sec=1, estimated_cost_usd=first)
    path.write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    previous = {p: p.read_bytes() for p in (tmp_path / "summary.json", tmp_path / "report.md")}
    with path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({**row, "estimated_cost_usd": -1}) + "\n")

    with pytest.raises(ValueError, match="run 1 needs a nonnegative estimated_cost_usd"):
        write_report(tmp_path)
    for p, data in previous.items():
        assert p.read_bytes() == data


@pytest.mark.parametrize(
    "value,display",
    [
        (None, "Cost-of-Pass unavailable"),
        (0, "$0.0000"),
        (1e-8, "$1e-08"),
        (0.000049, "$4.9e-05"),
        (0.00005, "$0.0001"),
        (1, "$1.0000"),
    ],
)
def test_cost_display_preserves_small_positive_values(tmp_path, value, display):
    row = dict(config_id="c", latency_sec=1, success=True, estimated_cost_usd=value)
    (tmp_path / "runs.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    summary = json.loads((tmp_path / "summary.json").read_bytes())
    assert summary["configs"]["c"]["cost_of_pass"] == value
    assert f"| {display} |" in (tmp_path / "report.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("costs", [[5e-324, 0], [0, 5e-324, 0]])
def test_cost_underflow_keeps_last_report(tmp_path, costs):
    source = tmp_path / "runs.jsonl"
    row = dict(config_id="c", latency_sec=1, success=True, estimated_cost_usd=0)
    source.write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    saved = {p: p.read_bytes() for p in (tmp_path / "report.md", tmp_path / "summary.json")}
    source.write_text("".join(json.dumps(dict(row, estimated_cost_usd=c)) + "\n" for c in costs), encoding="utf-8")
    with pytest.raises(ValueError, match="cost_of_pass underflow"):
        write_report(tmp_path)
    for path, expected in saved.items():
        assert path.read_bytes() == expected


@pytest.mark.parametrize("other,expected", [(None, None), (5e-324, 5e-324), (0, 0)])
def test_cost_underflow_boundary(tmp_path, other, expected):
    row = dict(config_id="c", latency_sec=1, success=True)
    costs = [0 if other == 0 else 5e-324, other]
    rows = [json.dumps(dict(row, estimated_cost_usd=c)) for c in costs]
    (tmp_path / "runs.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
    write_report(tmp_path)
    summary = json.loads((tmp_path / "summary.json").read_bytes())
    assert summary["configs"]["c"]["cost_of_pass"] == expected


@pytest.mark.parametrize("token", ["1e-400", "-1e-400", "0.10E-999"])
def test_json_underflow_preserves_outputs(tmp_path, token):
    source = tmp_path / "runs.jsonl"
    line = '{"config_id":"c","latency_sec":1,"success":true,"estimated_cost_usd":%s}\n'
    source.write_text(line % "0", encoding="utf-8")
    write_report(tmp_path)
    saved = {p: p.read_bytes() for p in (tmp_path / "report.md", tmp_path / "summary.json")}
    source.write_text(line % token, encoding="utf-8")
    with pytest.raises(ValueError, match="runs.jsonl.*underflow"):
        write_report(tmp_path)
    for path, expected in saved.items():
        assert path.read_bytes() == expected


@pytest.mark.parametrize("token,expected", [("0e-400", 0), ("-0.00E3", 0), ("5e-324", 5e-324)])
def test_json_underflow_boundary(tmp_path, token, expected):
    line = '{"config_id":"c","latency_sec":1,"success":true,"estimated_cost_usd":%s}\n'
    (tmp_path / "runs.jsonl").write_text(line % token, encoding="utf-8")
    write_report(tmp_path)
    data = json.loads((tmp_path / "summary.json").read_bytes())
    assert data["configs"]["c"]["cost_of_pass"] == expected


def test_summary_underflow(tmp_path):
    from agentlab.report import check_report

    line = '{"config_id":"c","latency_sec":1,"success":true,"estimated_cost_usd":0}\n'
    (tmp_path / "runs.jsonl").write_text(line, encoding="utf-8")
    write_report(tmp_path)
    path = tmp_path / "summary.json"
    saved = path.read_text(encoding="utf-8")
    key = '"cost_of_pass": 0.0'
    assert key in saved
    path.write_text(saved.replace(key, '"cost_of_pass": 0e-400'), encoding="utf-8")
    check_report(tmp_path)
    path.write_text(saved.replace(key, '"cost_of_pass": 1e-400'), encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="summary.json.*underflow"):
        check_report(tmp_path)
    assert path.read_bytes() == before


def test_group_collision(tmp_path):
    source = tmp_path / "runs.jsonl"
    rows = [
        {"agent_id": "team/a", "config_id": "base", "success": True, "latency_sec": 1},
        {"agent_id": "team", "config_id": "a/base", "success": False, "latency_sec": 2},
    ]
    source.write_text(json.dumps(rows[0]) + "\n", encoding="utf-8")
    write_report(tmp_path)
    paths = (tmp_path / "summary.json", tmp_path / "report.md")
    saved = [path.read_bytes() for path in paths]
    assert json.loads(saved[0])["agent_configs"]["team/a/base"]["runs"] == 1
    with source.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(rows[1]) + "\n")
    with pytest.raises(ValueError, match="ambiguous agent/config"):
        write_report(tmp_path)
    assert [path.read_bytes() for path in paths] == saved


@pytest.mark.parametrize("field", ["config_id", "agent_id"])
@pytest.mark.parametrize("invalid", [1, True, None])
def test_group_id_type(tmp_path, field, invalid):
    source = tmp_path / "runs.jsonl"
    row = {"agent_id": "a", "config_id": "base", "success": True, "latency_sec": 1}
    row[field] = str(invalid)
    source.write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    paths = (tmp_path / "summary.json", tmp_path / "report.md")
    saved = [path.read_bytes() for path in paths]
    with source.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({**row, field: invalid, "success": False}) + "\n")
    with pytest.raises(ValueError, match=field):
        write_report(tmp_path)
    assert [path.read_bytes() for path in paths] == saved


@pytest.mark.parametrize("reverse", [False, True])
def test_missing_agent_collision(tmp_path, reverse):
    source = tmp_path / "runs.jsonl"
    legacy = {"config_id": "base", "success": True, "latency_sec": 1}
    explicit = {**legacy, "agent_id": "?", "success": False}
    rows = [explicit, legacy] if reverse else [legacy, explicit]
    source.write_text(json.dumps(rows[0]) + "\n", encoding="utf-8")
    write_report(tmp_path)
    paths = (tmp_path / "summary.json", tmp_path / "report.md")
    saved = [path.read_bytes() for path in paths]
    assert json.loads(saved[0])["agent_configs"]["?/base"]["runs"] == 1
    with source.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(rows[1]) + "\n")
    with pytest.raises(ValueError, match="ambiguous agent/config"):
        write_report(tmp_path)
    assert [path.read_bytes() for path in paths] == saved


@pytest.mark.parametrize("field", ["config_id", "agent_id"])
@pytest.mark.parametrize("value", [" base", "base ", "base\t", " "])
def test_group_boundary_space(tmp_path, field, value):
    source = tmp_path / "runs.jsonl"
    row = {"agent_id": "base", "config_id": "base", "success": True, "latency_sec": 1}
    source.write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    paths = (tmp_path / "summary.json", tmp_path / "report.md")
    before = [p.read_bytes() for p in paths]
    with source.open("a", encoding="utf-8") as out:
        out.write(json.dumps({**row, field: value, "success": False}) + "\n")
    with pytest.raises(ValueError, match=field):
        write_report(tmp_path)
    assert [p.read_bytes() for p in paths] == before


@pytest.mark.parametrize("field", ["agent_id", "config_id"])
@pytest.mark.parametrize("bad", ["base|2", "base  2", "base\n2", "base\t2"])
def test_group_table_ambiguity_preserves_report(tmp_path, field, bad):
    row = {"agent_id": "a", "config_id": "b", "success": True, "latency_sec": 1, field: "base 2"}
    source = tmp_path / "runs.jsonl"
    source.write_text(json.dumps(row) + "\n", encoding="utf-8")
    write_report(tmp_path)
    paths = (tmp_path / "summary.json", tmp_path / "report.md")
    previous = [p.read_bytes() for p in paths]
    with source.open("a", encoding="utf-8") as out:
        out.write(json.dumps({**row, field: bad}) + "\n")
    with pytest.raises(ValueError, match=field):
        write_report(tmp_path)
    assert [p.read_bytes() for p in paths] == previous
