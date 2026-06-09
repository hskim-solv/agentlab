from pathlib import Path

import pytest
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


def test_matrix_generate_reports_unsupported_features_as_cli_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    output = tmp_path / "ablation.yaml"

    with pytest.raises(SystemExit) as exc_info:
        main(["matrix", "generate", "--features", "rules,memory", "--output", str(output)])

    assert exc_info.value.code == 2
    assert "unsupported feature(s): memory" in capsys.readouterr().err
    assert not output.exists()
