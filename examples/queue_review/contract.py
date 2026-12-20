"""Frozen fictional queue task and two fixed patches for the shell adapter.

Only the task and its visible check are copied into the temporary repository.
All ten external examples remain with the evaluator. The digest detects drift
between runs of this demonstration. It is not an authenticity guarantee.
"""

from copy import deepcopy
from hashlib import sha256
import json

PROTOCOL = "59032b2ce9b5a7c3a8e6c0bf4ee7dfbb3c8f42548a4d03b1df45b4fe44d398e5"
SOURCE_HASH = {
    "first": "5ea54da3c9f4d6f1e80b7c4b3f2a0a5ee1f6134b2b86c665eed1dc2825a41e3d",
    "revised": "c8ff4225223effd38356e051e4d8635e64c8a18659e3c0af10574b72b16bc6f5",
}
SOLUTIONS = {
    "first": """def pick(items, limit):
    ordered = sorted(items, key=lambda pair: -pair[1])
    return [key for key, _ in ordered[:limit]]
""",
    "revised": """def pick(items, limit):
    if limit < 0:
        raise ValueError("limit must be nonnegative")
    priorities = {}
    for raw, score in items:
        label = raw.strip()
        if label:
            priorities.setdefault(label, score)
    return sorted(priorities, key=priorities.get, reverse=True)[:limit]
""",
}

_CRITERIA = {
    "id": "queue-v1",
    "description": (
        "Implement pick(items, limit) where each item is a pair of (label string, "
        "integer priority). Reject negative limits with ValueError. Trim whitespace, "
        "drop empty labels, deduplicate case-sensitively by keeping the first score, "
        "then sort by descending priority with stable ties. Apply the nonnegative "
        "limit last. Never mutate the input."
    ),
    "visible": {
        "items": [["a", 1], ["b", 5], ["c", 2]],
        "limit": 2,
        "expected": ["b", "c"],
    },
    "external": [
        {
            "id": "stable-tie",
            "items": [["z", 5], ["a", 5], ["b", 9]],
            "limit": 3,
            "expected": ["b", "z", "a"],
        },
        {
            "id": "first-wins",
            "items": [["z", 2], ["a", 5], ["z", 12]],
            "limit": 3,
            "expected": ["a", "z"],
        },
        {
            "id": "blank",
            "items": [["", 9], [" \t ", 8], ["u", 3]],
            "limit": 3,
            "expected": ["u"],
        },
        {
            "id": "trim",
            "items": [["x ", 5], [" x", 3], ["y", 4]],
            "limit": 3,
            "expected": ["x", "y"],
        },
        {
            "id": "cap-after-filter",
            "items": [["", 9], ["z", 5], ["z", 5], ["x", 3]],
            "limit": 2,
            "expected": ["z", "x"],
        },
        {
            "id": "case-sensitive",
            "items": [["A", 2], ["a", 3], ["B", 1]],
            "limit": 3,
            "expected": ["a", "A", "B"],
        },
        {"id": "empty", "items": [], "limit": 10, "expected": []},
        {"id": "zero", "items": [["z", 1]], "limit": 0, "expected": []},
        {"id": "negative", "items": [["z", 1]], "limit": -1, "expected": "ValueError"},
        {
            "id": "combined",
            "items": [[" y", 4], ["", 8], ["w", 4], ["y", 11], ["q", 3]],
            "limit": 2,
            "expected": ["y", "w"],
        },
    ],
    "rule": (
        "Block on any visible failure, failed command, absent or changed criteria, "
        "external failure, mutated input or changed file outside selection.py. "
        "A passing correction still requires review. Record machine requests "
        "separately from human actions."
    ),
}


def criteria() -> dict:
    data = deepcopy(_CRITERIA)
    encoded = json.dumps(
        data, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode()
    if sha256(encoded).hexdigest() != PROTOCOL:
        raise ValueError("review criteria changed")
    external = data["external"]
    if len({r["id"] for r in external}) != len(external) or len(external) != 10:
        raise ValueError("unexpected case IDs")
    return data


def solution(variant: str) -> str:
    if variant not in SOURCE_HASH:
        raise ValueError("unknown variant")
    source = SOLUTIONS[variant]
    if sha256(source.encode()).hexdigest() != SOURCE_HASH[variant]:
        raise ValueError("scripted source changed")
    return source
