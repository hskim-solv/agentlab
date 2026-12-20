"""Compare two scripted fixes with the same checks in disposable repositories.

Run PYTHONPATH=src python3 -m examples.queue_review.review from the repository
root with Git and Bash installed. This standalone simulation uses no live agent.
It only runs the two trusted patches embedded in this example.
"""

from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import shlex
import subprocess
import tempfile
from unittest.mock import patch

from agentlab.models import Agent, Experiment, ExecutionConfig, HarnessConfig, Task
from agentlab.runner import run_experiment

from .contract import PROTOCOL, SOURCE_HASH, criteria, solution

BASE_CODE = "def pick(items, limit):\n    raise NotImplementedError\n"


def require(check, message):
    if not check:
        raise ValueError(message)


def correct(row, expected):
    if not row["unchanged"]:
        return False
    if expected == "ValueError":
        return row["raised"] == "ValueError" and row["got"] is None
    return row["raised"] is None and row["got"] == expected


def assess(pick, case):
    items = deepcopy(case["items"])
    got = raised = None
    try:
        got = pick(items, case["limit"])
    except Exception as exc:
        raised = type(exc).__name__
    row = dict(
        case=case["id"],
        expected=case["expected"],
        got=got,
        raised=raised,
        unchanged=items == case["items"],
    )
    row["passed"] = correct(row, case["expected"])
    return row


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True).rstrip(
        "\n"
    )


def build_repo(root, contract):
    repo = root / "fixture"
    repo.mkdir()
    (repo / "selection.py").write_text(BASE_CODE, encoding="utf-8")
    ex = contract["visible"]
    visible = (
        "from selection import pick\n"
        f"if pick({ex['items']!r}, {ex['limit']}) != {ex['expected']!r}: raise SystemExit(1)\n"
    )
    (repo / "visible.py").write_text(visible, encoding="utf-8")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "selection.py", "visible.py")
    git(
        repo,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=local.invalid",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        "synthetic queue",
    )
    return repo


def evaluate(variant):
    """Reproduce the shell patch, verify its scope, then evaluate externally."""
    contract = criteria()
    source = solution(variant)
    with tempfile.TemporaryDirectory(prefix="queue-check-") as folder:
        root = Path(folder).resolve()
        # Keep the fixture isolated even if invoked from a Git hook. The runner
        # creates its own scratch area underneath tempfile.gettempdir().
        env = dict(
            PATH=os.environ["PATH"],
            HOME=str(root),
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
            PYTHONDONTWRITEBYTECODE="1",
        )
        with (
            patch.dict(os.environ, env, clear=True),
            patch.object(tempfile, "tempdir", str(root)),
        ):
            repo = build_repo(root, contract)
            base = git(repo, "rev-parse", "HEAD")
            task = Task(
                "queue",
                str(repo),
                base,
                contract["description"],
                "python3 -B visible.py",
                15,
            )
            agent = Agent(
                variant, "shell", "printf %s " + shlex.quote(source) + " > selection.py"
            )
            experiment = Experiment(
                "review",
                [agent],
                [task.id],
                {"plain": HarnessConfig("plain")},
                ExecutionConfig(),
            )
            logs = run_experiment(experiment, {task.id: task}, root / "out")
            (record,) = [
                json.loads(line)
                for line in (logs / "runs.jsonl").read_text().splitlines()
            ]
            workspace = Path(record["workspace"]).resolve()
            require(
                workspace.is_relative_to(root) and workspace != repo, "workspace scope"
            )
            require(git(workspace, "rev-parse", "HEAD") == base, "unexpected commit")
            require(
                git(workspace, "status", "--porcelain", "-uall") == " M selection.py",
                "unexpected file change",
            )
            require(
                {p.name for p in workspace.iterdir()}
                == {".git", "selection.py", "visible.py"},
                "unexpected workspace files",
            )
            require(
                (workspace / "visible.py").read_bytes()
                == (repo / "visible.py").read_bytes(),
                "visible drift",
            )
            target = workspace / "selection.py"
            require(
                target.is_file()
                and not target.is_symlink()
                and target.read_bytes() == source.encode(),
                "patch mismatch",
            )
            file_hash = sha256(target.read_bytes()).hexdigest()
            pick = runpy.run_path(str(target))["pick"]
            outcomes = [assess(pick, case) for case in contract["external"]]
    require(criteria() == contract, "criteria drift")
    passed = sum(r["passed"] for r in outcomes)
    good = (
        passed == len(outcomes)
        and record["agent_exit_code"] == record["eval_exit_code"] == 0
    )
    return dict(
        variant=variant,
        mode="scripted_shell",
        criteria_hash=PROTOCOL,
        file_hash=file_hash,
        changed=["selection.py"],
        visible_exit=record["eval_exit_code"],
        agent_exit=record["agent_exit_code"],
        passed=passed,
        total=len(outcomes),
        outcomes=outcomes,
        decision="ready_for_review" if good else "needs_revision",
    )


def flow(results):
    """Check the scripted sequence. A revision request here is only a local event."""
    cases = criteria()["external"]
    require(
        [r["variant"] for r in results] in (["first"], ["first", "revised"]),
        "variant order",
    )
    events = []
    for i, row in enumerate(results):
        variant = row["variant"]
        require(row["mode"] == "scripted_shell", "wrong mode")
        require(row["criteria_hash"] == PROTOCOL, "different criteria")
        require(row["file_hash"] == SOURCE_HASH[variant], "wrong patch")
        require(row["changed"] == ["selection.py"], "unapproved files")
        require(
            row["agent_exit"] == row["visible_exit"] == 0, "shell or visible failure"
        )
        outcomes = row["outcomes"]
        require(
            [r["case"] for r in outcomes] == [c["id"] for c in cases],
            "case order or coverage",
        )
        for item, ref in zip(outcomes, cases, strict=True):
            require(
                item["expected"] == ref["expected"]
                and type(item["unchanged"]) is bool
                and item["passed"] is correct(item, ref["expected"]),
                "case verdict",
            )
        misses = [item["case"] for item in outcomes if not item["passed"]]
        require(
            row["passed"] == len(cases) - len(misses) and row["total"] == len(cases),
            "counts",
        )
        require(misses if i == 0 else not misses, "unexpected screening decision")
        require(
            row["decision"] == ("needs_revision" if misses else "ready_for_review"),
            "inconsistent decision",
        )
        events.append(
            dict(
                seq=len(events) + 1,
                kind="assessment",
                variant=variant,
                decision=row["decision"],
                misses=misses,
                criteria=PROTOCOL,
                source=row["file_hash"],
            )
        )
        if misses:
            events.append(
                dict(
                    seq=len(events) + 1,
                    kind="request_revision",
                    actor="automated_check",
                    origin=row["file_hash"],
                    reason=misses,
                )
            )
    return events


def review():
    runs = [evaluate("first")]
    flow(runs)
    runs.append(evaluate("revised"))
    return runs, flow(runs)


if __name__ == "__main__":
    runs, events = review()
    for row in runs:
        print(
            row["variant"],
            "visible exit",
            row["visible_exit"],
            "external",
            row["passed"],
            "/",
            row["total"],
            row["decision"],
        )
        print(
            "missed",
            ", ".join(r["case"] for r in row["outcomes"] if not r["passed"]) or "none",
        )
    print(
        "automated revision requests",
        sum(e["kind"] == "request_revision" for e in events),
    )
