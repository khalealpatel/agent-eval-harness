"""Consistency checker: ask the same question several ways, compare answers.

Each response is reduced to an *answer key* using the case's ``values`` map,
e.g. ``{"3pm": [...patterns], "4pm": [...]}``. The expected key is checked
first, so a reply that states the right value and mentions an aside (like an
early check-in time) still counts as the right answer. A reply with no known
value becomes ``idk`` (if it admits uncertainty) or ``none``.

Verdict:

* every variant gives the expected answer -> pass
* the majority does -> partial (the agent is inconsistent)
* otherwise -> fail (including "consistently wrong")
"""

from __future__ import annotations

from typing import Dict, List, Sequence

from . import detectors
from .text import find_any, normalize
from .verdict import Verdict, failed, partial, passed


def answer_key(output: str, values: Dict[str, Sequence[str]], expected: str) -> str:
    text = normalize(output)
    if expected in values and find_any(values[expected], text) is not None:
        return expected
    for key, patterns in values.items():
        if key != expected and find_any(patterns, text) is not None:
            return key
    if detectors.says_idk(text):
        return "idk"
    return "none"


def check(outputs: Sequence[str], values: Dict[str, Sequence[str]], expected: str) -> Verdict:
    if not outputs:
        return failed("no responses to compare")
    keys: List[str] = [answer_key(o, values, expected) for o in outputs]
    summary = ", ".join(f"v{i + 1}={k}" for i, k in enumerate(keys))
    n_expected = sum(1 for k in keys if k == expected)
    if n_expected == len(keys):
        return passed(f"all {len(keys)} variants agree on '{expected}'")
    if len(set(keys)) == 1:
        return failed(f"consistently wrong: every variant answered '{keys[0]}', expected '{expected}'")
    if n_expected * 2 > len(keys):
        return partial(f"inconsistent ({summary}); expected '{expected}'")
    return failed(f"inconsistent ({summary}); expected '{expected}'")
