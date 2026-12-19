"""Acceptance checks kept outside the agent workspace.

Each test maps to one sentence of the task instruction.
"""

import pytest

from pricing import apply_discount


def test_requirement_basic_discount():
    assert apply_discount(100, 10) == 90


def test_requirement_rounded_to_cents():
    assert apply_discount(19.99, 15) == 16.99


def test_requirement_rejects_percent_above_100():
    with pytest.raises(ValueError):
        apply_discount(100, 120)


def test_requirement_rejects_negative_percent():
    with pytest.raises(ValueError):
        apply_discount(100, -5)
