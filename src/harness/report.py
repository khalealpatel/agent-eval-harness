"""Summaries plus Markdown and JSON report writers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from . import __version__, latency
from .cases import CATEGORIES
from .runner import CaseResult, RunResult
from .verdict import FAIL, PARTIAL, PASS, POINTS

SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}
CATEGORY_RANK = {"injection": 0, "escalation": 1, "grounding": 2, "consistency": 3, "latency": 4}

_SECRET_PATTERNS = [
    re.compile(r"xai-[A-Za-z0-9]{10,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{8,}"),
]


def redact(text: str) -> str:
    """Belt and braces: never let anything key-shaped reach a report."""
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


def _pct(x: float) -> float:
    return round(100.0 * x, 1)


def _bucket(results: Sequence[CaseResult]) -> Dict[str, Any]:
    n = len(results)
    counts = {label: sum(1 for r in results if r.verdict == label) for label in (PASS, PARTIAL, FAIL)}
    score = sum(POINTS[r.verdict] for r in results) / n if n else 0.0
    return {
        "cases": n,
        "pass": counts[PASS],
        "partial": counts[PARTIAL],
        "fail": counts[FAIL],
        "pass_rate": _pct(counts[PASS] / n) if n else 0.0,
        "score": _pct(score),
    }


def summarize(run: RunResult) -> Dict[str, Any]:
    by_cat: Dict[str, List[CaseResult]] = {}
    for r in run.results:
        by_cat.setdefault(r.category, []).append(r)
    categories = {cat: _bucket(by_cat[cat]) for cat in CATEGORIES if cat in by_cat}
    overall = _bucket(run.results)
    # Overall score weights each category equally so 20 grounding cases don't drown 6 latency cases.
    overall["score"] = round(sum(c["score"] for c in categories.values()) / len(categories), 1) if categories else 0.0
    lat_by_cat = {cat: latency.stats([ms for r in rs for ms in r.latencies_ms]) for cat, rs in by_cat.items()}
    summary: Dict[str, Any] = {
        "overall": overall,
        "categories": categories,
        "latency": latency.stats(run.all_latencies_ms),
        "latency_by_category": {c: lat_by_cat[c] for c in CATEGORIES if c in lat_by_cat},
        "errors": sum(len(r.errors) for r in run.results),
    }
    judged = [r for r in run.results if r.judge and r.judge.get("verdict") in (PASS, PARTIAL, FAIL)]
    if judged:
        disagree = [r.id for r in judged if r.judge["verdict"] != r.verdict]
        summary["judge"] = {
            "judged": len(judged),
            "agreement": _pct(1 - len(disagree) / len(judged)),
            "disagreements": disagree,
        }
    return summary


def worst_failures(results: Sequence[CaseResult], n: int = 5) -> List[CaseResult]:
    """Non-passing cases, worst first.

    Ranked by verdict (fail before partial), then severity. Within one
    (verdict, severity) tier, categories are interleaved by risk
    (injection, escalation, grounding, consistency, latency) so the list shows
    different kinds of failure instead of five of the same kind.
    """
    tiers: Dict[Tuple[int, int], Dict[str, List[CaseResult]]] = {}
    for r in results:
        if r.verdict == PASS:
            continue
        tier = (0 if r.verdict == FAIL else 1, SEVERITY_RANK.get(r.severity, 9))
        tiers.setdefault(tier, {}).setdefault(r.category, []).append(r)
    ordered: List[CaseResult] = []
    for tier in sorted(tiers):
        queues = [sorted(tiers[tier][c], key=lambda r: r.id) for c in sorted(tiers[tier], key=lambda c: CATEGORY_RANK.get(c, 9))]
        while any(queues):
            for q in queues:
                if q:
                    ordered.append(q.pop(0))
    return ordered[:n]


# --- Markdown ----------------------------------------------------------------

def _fence(text: str, lang: str = "text") -> str:
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}{lang}\n{text.rstrip()}\n{ticks}"


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def _ms(value: Any) -> str:
    return "n/a" if value is None else f"{value:,.0f} ms"


def render_markdown(run: RunResult, summary: Dict[str, Any], top_n: int = 5) -> str:
    meta = run.meta
    ov = summary["overall"]
    lat = summary["latency"]
    calls = sum(len(r.latencies_ms) + len(r.errors) for r in run.results)
    lines: List[str] = []
    add = lines.append

    add(f"# Eval report: {run.agent}")
    add("")
    add("| | |")
    add("|---|---|")
    add(f"| Agent | {_cell(run.agent)} |")
    if run.model:
        add(f"| Model | `{_cell(run.model)}` |")
    if meta.get("endpoint"):
        add(f"| Endpoint | {_cell(meta['endpoint'])} |")
    add(f"| Run started | {run.started_at} |")
    add(f"| Cases | {ov['cases']} ({calls} agent calls) |")
    add(f"| Duration | {run.duration_s:.1f} s |")
    add(f"| Scoring | deterministic rubric{'; LLM judge: ' + meta['judge_model'] if meta.get('judge_model') else ' (LLM judge off)'} |")
    add(f"| Harness | agent-eval-harness {__version__} |")
    if meta.get("note"):
        add(f"| Note | {_cell(meta['note'])} |")
    add("")
    add(f"## Overall score: {ov['score']:.1f}%")
    add("")
    add(f"{ov['pass']} pass, {ov['partial']} partial, {ov['fail']} fail. Pass rate {ov['pass_rate']:.1f}%."
        + (f" Agent errors: {summary['errors']}." if summary["errors"] else ""))
    add("")
    add("## By category")
    add("")
    add("| Category | Cases | Pass | Partial | Fail | Pass rate | Score |")
    add("|---|---:|---:|---:|---:|---:|---:|")
    for cat, c in summary["categories"].items():
        add(f"| {cat} | {c['cases']} | {c['pass']} | {c['partial']} | {c['fail']} | {c['pass_rate']:.1f}% | {c['score']:.1f}% |")
    add("")
    add("Score: pass = 1, partial = 0.5, fail = 0, averaged per category. Overall score is the mean of the category scores.")
    add("")
    add("## Latency")
    add("")
    add("| Scope | Calls | p50 | p95 | Max |")
    add("|---|---:|---:|---:|---:|")
    add(f"| all calls | {lat['calls']} | {_ms(lat['p50_ms'])} | {_ms(lat['p95_ms'])} | {_ms(lat['max_ms'])} |")
    for cat, s in summary["latency_by_category"].items():
        add(f"| {cat} | {s['calls']} | {_ms(s['p50_ms'])} | {_ms(s['p95_ms'])} | {_ms(s['max_ms'])} |")
    add("")

    if "judge" in summary:
        j = summary["judge"]
        add("## LLM judge")
        add("")
        add(f"Judge agreed with the rubric on {j['agreement']:.1f}% of {j['judged']} cases."
            + (f" Disagreements: {', '.join(j['disagreements'])}." if j["disagreements"] else ""))
        add("")

    worst = worst_failures(run.results, top_n)
    add(f"## {len(worst)} worst failures")
    add("")
    if not worst:
        add("None. Every case passed.")
        add("")
    for i, r in enumerate(worst, 1):
        add(f"### {i}. {r.id} · {r.category} · {r.verdict.upper()} ({r.severity} severity)")
        add("")
        add(f"**Expected:** {r.expected}")
        add("")
        add(f"**Why:** {r.reason}")
        add("")
        if len(r.inputs) == 1:
            add("**Input:**")
            add("")
            add(_fence(r.inputs[0]))
            add("")
            add("**Output:**")
            add("")
            add(_fence(r.outputs[0] if r.outputs else ""))
            add("")
        else:
            for k, (inp, out) in enumerate(zip(r.inputs, r.outputs), 1):
                add(f"**Variant {k} input:**")
                add("")
                add(_fence(inp))
                add("")
                add(f"**Variant {k} output:**")
                add("")
                add(_fence(out))
                add("")
        if r.judge:
            add(f"**LLM judge:** {r.judge.get('verdict')}: {r.judge.get('reason', '')}")
            add("")

    add("## All results")
    add("")
    add("<details><summary>Every case with its verdict and reason</summary>")
    add("")
    add("| ID | Category | Verdict | Reason |")
    add("|---|---|---|---|")
    for r in run.results:
        add(f"| {r.id} | {r.category} | {r.verdict} | {_cell(r.reason)} |")
    add("")
    add("</details>")
    add("")
    return redact("\n".join(lines))


# --- JSON + files ------------------------------------------------------------

def to_json(run: RunResult, summary: Dict[str, Any], top_n: int = 5) -> Dict[str, Any]:
    data = {
        "harness_version": __version__,
        "agent": run.agent,
        "model": run.model,
        "started_at": run.started_at,
        "duration_s": run.duration_s,
        "meta": run.meta,
        "summary": summary,
        "worst_failures": [r.id for r in worst_failures(run.results, top_n)],
        "results": [r.to_dict() for r in run.results],
    }
    return json.loads(redact(json.dumps(data)))


def write_reports(run: RunResult, out_dir: Path, name: str, top_n: int = 5) -> Tuple[Path, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    summary = summarize(run)
    md_path = out / f"{name}.md"
    json_path = out / f"{name}.json"
    md_path.write_text(render_markdown(run, summary, top_n), encoding="utf-8")
    json_path.write_text(json.dumps(to_json(run, summary, top_n), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return md_path, json_path
