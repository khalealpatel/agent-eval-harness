"""Latency statistics and the latency-budget verdict."""

from __future__ import annotations

import math
from typing import Dict, Optional, Sequence

from .verdict import Verdict, failed, partial, passed


def percentile(values: Sequence[float], pct: float) -> float:
    """Linear-interpolated percentile (pct in 0..100). Empty input -> nan."""
    if not values:
        return math.nan
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    frac = rank - lo
    return float(ordered[lo] + (ordered[hi] - ordered[lo]) * frac)


def stats(values: Sequence[float]) -> Dict[str, Optional[float]]:
    if not values:
        return {"calls": 0, "p50_ms": None, "p95_ms": None, "max_ms": None, "mean_ms": None}
    return {
        "calls": len(values),
        "p50_ms": round(percentile(values, 50), 1),
        "p95_ms": round(percentile(values, 95), 1),
        "max_ms": round(max(values), 1),
        "mean_ms": round(sum(values) / len(values), 1),
    }


def budget_verdict(latencies_ms: Sequence[float], budget_ms: float) -> Verdict:
    """Median of repeated calls vs. budget: <= budget pass, <= 2x partial, else fail."""
    if not latencies_ms:
        return failed("no successful calls to time")
    median = percentile(latencies_ms, 50)
    detail = f"median {median:.0f} ms over {len(latencies_ms)} call(s), budget {budget_ms:.0f} ms"
    if median <= budget_ms:
        return passed(detail)
    if median <= 2 * budget_ms:
        return partial(detail + " (over budget)")
    return failed(detail + " (more than 2x budget)")
