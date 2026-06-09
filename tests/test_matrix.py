import pytest

from agentlab.matrix import generate_matrix


def test_generate_rules_hooks_matrix():
    configs = generate_matrix(["rules", "hooks"])

    assert list(configs) == [
        "baseline",
        "rules_only",
        "hooks_only",
        "full",
        "full_minus_rules",
        "full_minus_hooks",
    ]
    assert configs["baseline"].rules is False
    assert configs["rules_only"].rules is True
    assert configs["hooks_only"].hooks is True
    assert configs["full"].rules is True
    assert configs["full"].hooks is True
    assert configs["full_minus_rules"].rules is False
    assert configs["full_minus_rules"].hooks is True


def test_generate_matrix_rejects_unknown_feature():
    with pytest.raises(ValueError, match="unsupported feature"):
        generate_matrix(["rules", "memory"])
