from pathlib import Path

import yaml

from agentlab.cli import main


def test_matrix_generate_writes_yaml(tmp_path: Path):
    output = tmp_path / "ablation.yaml"

    exit_code = main(["matrix", "generate", "--features", "rules,hooks", "--output", str(output)])

    text = output.read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    assert exit_code == 0
    assert "baseline:" in text
    assert "rules_only:" in text
    assert "full_minus_hooks:" in text
    assert data["configs"]["baseline"] == {"rules": False, "hooks": False, "skills": False}
    assert data["configs"]["full"] == {"rules": True, "hooks": True, "skills": False}
