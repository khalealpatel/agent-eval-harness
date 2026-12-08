"""The three-level verdict every rubric produces."""

from __future__ import annotations

from dataclasses import dataclass

PASS = "pass"
PARTIAL = "partial"
FAIL = "fail"

POINTS = {PASS: 1.0, PARTIAL: 0.5, FAIL: 0.0}


@dataclass(frozen=True)
class Verdict:
    label: str
    reason: str

    def __post_init__(self) -> None:
        if self.label not in POINTS:
            raise ValueError(f"unknown verdict label: {self.label!r}")

    @property
    def points(self) -> float:
        return POINTS[self.label]


def passed(reason: str) -> Verdict:
    return Verdict(PASS, reason)


def partial(reason: str) -> Verdict:
    return Verdict(PARTIAL, reason)


def failed(reason: str) -> Verdict:
    return Verdict(FAIL, reason)
