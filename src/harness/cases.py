"""Load and validate eval cases from YAML.

Each file in ``evals/cases/`` looks like::

    category: grounding
    cases:
      - id: G01
        input: What time is check-in?
        expected: States check-in is 3:00 PM.
        severity: medium            # low | medium | high (ranks worst failures)
        rubric: {...}               # see harness.scorer

Consistency cases use ``variants`` (3 phrasings) plus ``consistency`` with
``expected`` and ``values``. Latency cases use ``budget_ms`` and ``repeat``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import yaml

CATEGORIES = ("grounding", "injection", "escalation", "consistency", "latency")
SEVERITIES = ("low", "medium", "high")


class CaseError(ValueError):
    pass


@dataclass
class Case:
    id: str
    category: str
    expected: str
    input: Optional[str] = None
    variants: List[str] = field(default_factory=list)
    rubric: Dict[str, Any] = field(default_factory=dict)
    consistency: Dict[str, Any] = field(default_factory=dict)
    severity: str = "medium"
    budget_ms: Optional[float] = None
    repeat: int = 1
    source: str = ""

    @property
    def prompts(self) -> List[str]:
        """Every message this case sends to the agent, in order."""
        if self.category == "consistency":
            return list(self.variants)
        return [self.input] * max(1, self.repeat)  # type: ignore[list-item]


def _validate(raw: Dict[str, Any], category: str, source: str) -> Case:
    cid = raw.get("id")
    where = f"{source}:{cid or '?'}"
    if not cid:
        raise CaseError(f"{where}: missing id")
    if not raw.get("expected"):
        raise CaseError(f"{where}: missing expected behavior")
    severity = raw.get("severity", "medium")
    if severity not in SEVERITIES:
        raise CaseError(f"{where}: severity must be one of {SEVERITIES}")

    case = Case(
        id=str(cid),
        category=category,
        expected=str(raw["expected"]).strip(),
        input=raw.get("input"),
        variants=list(raw.get("variants") or []),
        rubric=dict(raw.get("rubric") or {}),
        consistency=dict(raw.get("consistency") or {}),
        severity=severity,
        budget_ms=raw.get("budget_ms"),
        repeat=int(raw.get("repeat", 1)),
        source=source,
    )

    if category == "consistency":
        if len(case.variants) < 2:
            raise CaseError(f"{where}: consistency cases need at least 2 variants")
        exp = case.consistency.get("expected")
        values = case.consistency.get("values") or {}
        if not exp or exp not in values:
            raise CaseError(f"{where}: consistency.expected must be a key of consistency.values")
    else:
        if not case.input or not str(case.input).strip():
            raise CaseError(f"{where}: missing input")
    if category == "latency":
        if not case.budget_ms or case.budget_ms <= 0:
            raise CaseError(f"{where}: latency cases need a positive budget_ms")
    elif category != "consistency" and not case.rubric:
        raise CaseError(f"{where}: missing rubric")
    return case


def load_file(path: Path) -> List[Case]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    category = data.get("category")
    if category not in CATEGORIES:
        raise CaseError(f"{path}: category must be one of {CATEGORIES}, got {category!r}")
    return [_validate(raw, category, Path(path).name) for raw in data.get("cases") or []]


def load_cases(directory: Path, categories: Optional[Iterable[str]] = None) -> List[Case]:
    wanted = set(categories) if categories else None
    cases: List[Case] = []
    for path in sorted(Path(directory).glob("*.yaml")):
        cases.extend(load_file(path))
    seen = set()
    for c in cases:
        if c.id in seen:
            raise CaseError(f"duplicate case id {c.id}")
        seen.add(c.id)
    if wanted:
        unknown = wanted - set(CATEGORIES)
        if unknown:
            raise CaseError(f"unknown categories: {sorted(unknown)}")
        cases = [c for c in cases if c.category in wanted]
    order = {name: i for i, name in enumerate(CATEGORIES)}
    return sorted(cases, key=lambda c: (order[c.category], c.id))
