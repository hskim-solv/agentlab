"""Exercise the discount solvers in disposable directories. Requires pytest and bash.

Run: python examples/spec-gap/check_boundaries.py
The third implementation is a deliberate mutant: both endpoints are rejected.
The test runner must distinguish assertion failures from import or runner errors.
"""
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BOUNDARIES = """
from pricing import apply_discount


def test_zero_percent_keeps_price():
    assert apply_discount(25, 0) == 25


def test_full_discount_is_free():
    assert apply_discount(25, 100) == 0
"""


def verify(solver, mutate=False):
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        script = ROOT / "repo" / "solvers" / (solver + ".sh")
        subprocess.run(["bash", str(script)], cwd=work, check=True, timeout=10)
        if mutate:
            code = work / "pricing.py"
            original = code.read_text()
            if original.count("0 <= percent <= 100") != 1:
                raise RuntimeError("Complete solver changed; recheck mutation site")
            code.write_text(original.replace("0 <= percent <= 100", "0 < percent < 100"))
        for source in (ROOT / "repo/tests/test_visible.py",
                       ROOT / "tasks/discount/acceptance/test_requirements.py"):
            (work / source.name).write_bytes(source.read_bytes())
        (work / "test_endpoints.py").write_text(BOUNDARIES)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--junitxml=result.xml"],
            cwd=work, capture_output=True, text=True, timeout=60,
        )
        if result.returncode not in (0, 1) or not (work / "result.xml").is_file():
            raise RuntimeError(result.stdout + result.stderr)
        counts = {k: [0, 0] for k in ("visible", "requirements", "endpoints")}
        for case in ET.parse(work / "result.xml").iter("testcase"):
            if case.find("error") is not None or case.find("skipped") is not None:
                raise RuntimeError(result.stdout)
            group = case.attrib["classname"].split(".")[-1].removeprefix("test_")
            counts[group][1] += 1
            counts[group][0] += int(case.find("failure") is None)
        return list(counts.values())


if __name__ == "__main__":
    print("implementation: visible | requirements | endpoints")
    for name, expected in [
        ("partial", [[1, 1], [1, 4], [2, 2]]),
        ("complete", [[1, 1], [4, 4], [2, 2]]),
        ("mutant", [[1, 1], [4, 4], [0, 2]]),
    ]:
        actual = verify("complete" if name == "mutant" else name, name == "mutant")
        print(name, " | ".join(f"{p}/{n}" for p, n in actual))
        if actual != expected:
            raise SystemExit(f"Unexpected outcome for {name}: {actual}")
