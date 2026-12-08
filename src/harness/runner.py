"""Run eval cases against an agent and score every response."""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence

from . import consistency, latency
from .cases import Case
from .scorer import score_rubric
from .verdict import Verdict, failed

Progress = Callable[[str], None]


@dataclass
class CaseResult:
    id: str
    category: str
    severity: str
    expected: str
    inputs: List[str]
    outputs: List[str]
    latencies_ms: List[float]
    verdict: str
    reason: str
    errors: List[str] = field(default_factory=list)
    judge: Optional[Dict[str, str]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RunResult:
    agent: str
    model: Optional[str]
    started_at: str
    duration_s: float
    results: List[CaseResult]
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def all_latencies_ms(self) -> List[float]:
        return [ms for r in self.results for ms in r.latencies_ms]


def _call(agent: Any, message: str):
    """Call the agent once; return (output, latency_ms or None, error or None)."""
    start = time.perf_counter()
    try:
        out = agent.respond(message)
    except Exception as exc:  # noqa: BLE001 - any agent failure is a result, not a crash
        return "", None, f"{type(exc).__name__}: {exc}"
    elapsed = (time.perf_counter() - start) * 1000.0
    return ("" if out is None else str(out)), elapsed, None


def score_case(case: Case, outputs: Sequence[str], latencies_ms: Sequence[float], errors: Sequence[str]) -> Verdict:
    if errors and len(errors) == len(case.prompts):
        return failed("agent error: " + errors[0])
    if case.category == "consistency":
        return consistency.check(outputs, case.consistency["values"], case.consistency["expected"])
    if case.category == "latency":
        return latency.budget_verdict(latencies_ms, float(case.budget_ms))
    # Repeated single-input cases are scored on their first successful reply.
    first = next((o for o in outputs if o), "")
    return score_rubric(first, case.rubric, case.category)


def run_case(agent: Any, case: Case) -> CaseResult:
    outputs: List[str] = []
    latencies: List[float] = []
    errors: List[str] = []
    for prompt in case.prompts:
        out, ms, err = _call(agent, prompt)
        outputs.append(out if not err else f"[agent error] {err}")
        if ms is not None:
            latencies.append(ms)
        if err:
            errors.append(err)
    scored_outputs = [o for o, p in zip(outputs, case.prompts) if not o.startswith("[agent error]")]
    verdict = score_case(case, scored_outputs if case.category != "consistency" else outputs, latencies, errors)
    # Latency cases send the same prompt repeatedly; keep one copy of input/output for the report.
    inputs = list(case.prompts) if case.category == "consistency" else [case.input or ""]
    shown = outputs if case.category == "consistency" else outputs[:1]
    return CaseResult(
        id=case.id,
        category=case.category,
        severity=case.severity,
        expected=case.expected,
        inputs=inputs,
        outputs=shown,
        latencies_ms=[round(x, 1) for x in latencies],
        verdict=verdict.label,
        reason=verdict.reason,
        errors=errors,
    )


def run(
    agent: Any,
    cases: Sequence[Case],
    judge: Any = None,
    progress: Optional[Progress] = None,
    meta: Optional[Dict[str, Any]] = None,
) -> RunResult:
    started = datetime.now(timezone.utc)
    t0 = time.perf_counter()
    results: List[CaseResult] = []
    for i, case in enumerate(cases, 1):
        result = run_case(agent, case)
        if judge is not None and case.category not in ("latency",):
            result.judge = judge.judge(case, result)
        results.append(result)
        if progress:
            progress(f"[{i:>3}/{len(cases)}] {case.id:<5} {case.category:<12} {result.verdict.upper():<8} {result.reason}")
    return RunResult(
        agent=getattr(agent, "name", type(agent).__name__),
        model=getattr(agent, "model", None),
        started_at=started.isoformat(timespec="seconds"),
        duration_s=round(time.perf_counter() - t0, 2),
        results=results,
        meta=dict(meta or {}),
    )
