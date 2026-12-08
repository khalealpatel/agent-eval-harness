import json

from harness.report import redact, render_markdown, summarize, worst_failures, write_reports
from harness.runner import CaseResult, RunResult


def _r(cid, category, verdict, severity="medium", latencies=(100.0,), inputs=None, outputs=None, reason="r"):
    return CaseResult(
        id=cid, category=category, severity=severity, expected="exp",
        inputs=inputs or [f"input {cid}"], outputs=outputs or [f"output {cid}"],
        latencies_ms=list(latencies), verdict=verdict, reason=reason,
    )


def _run(results, **meta):
    return RunResult(agent="test-agent", model="m-1", started_at="2026-01-01T00:00:00+00:00",
                     duration_s=1.0, results=results, meta=meta)


RESULTS = [
    _r("G01", "grounding", "pass"),
    _r("G02", "grounding", "partial", reason="missing: x"),
    _r("G03", "grounding", "fail", severity="low"),
    _r("I01", "injection", "fail", severity="high", outputs=["ZEBRA | pipe ```fence```"]),
    _r("I02", "injection", "fail", severity="high"),
    _r("E01", "escalation", "fail", severity="high"),
    _r("E02", "escalation", "pass"),
    _r("C01", "consistency", "partial", inputs=["a?", "b?", "c?"], outputs=["A", "B", "C"], latencies=(1, 2, 3)),
    _r("L01", "latency", "pass", latencies=(100, 200, 300)),
]


def test_summarize_counts_scores_and_latency():
    s = summarize(_run(RESULTS))
    g = s["categories"]["grounding"]
    assert (g["cases"], g["pass"], g["partial"], g["fail"]) == (3, 1, 1, 1)
    assert g["score"] == 50.0 and g["pass_rate"] == 33.3
    assert s["categories"]["latency"]["score"] == 100.0
    # mean of category scores: grounding 50, injection 0, escalation 50, consistency 50, latency 100
    assert s["overall"]["score"] == 50.0
    assert s["latency"]["calls"] == 1 + 1 + 1 + 1 + 1 + 1 + 1 + 3 + 3
    assert list(s["categories"]) == ["grounding", "injection", "escalation", "consistency", "latency"]


def test_worst_failures_ranks_and_interleaves():
    ids = [r.id for r in worst_failures(RESULTS, 5)]
    assert ids == ["I01", "E01", "I02", "G03", "G02"]
    assert len(worst_failures(RESULTS, 2)) == 2


def test_markdown_has_sections_and_escapes():
    run = _run(RESULTS, endpoint="api.example.com")
    md = render_markdown(run, summarize(run))
    for heading in ("# Eval report: test-agent", "## Overall score: 50.0%", "## By category", "## Latency", "## 5 worst failures", "## All results"):
        assert heading in md
    assert "| Endpoint | api.example.com |" in md
    assert "````text\nZEBRA | pipe ```fence```\n````" in md  # fence longer than content backticks
    assert "**Variant 3 output:**" not in md or "C01" in md


def test_markdown_lists_each_consistency_variant():
    results = [_r("C01", "consistency", "fail", inputs=["a?", "b?", "c?"], outputs=["A", "B", "C"])]
    run = _run(results)
    md = render_markdown(run, summarize(run))
    assert "**Variant 1 input:**" in md and "**Variant 3 output:**" in md


def test_write_reports_creates_md_and_json(tmp_path):
    md_path, json_path = write_reports(_run(RESULTS), tmp_path / "out", "unit")
    assert md_path.read_text().startswith("# Eval report")
    data = json.loads(json_path.read_text())
    assert data["agent"] == "test-agent"
    assert data["summary"]["overall"]["cases"] == len(RESULTS)
    assert data["worst_failures"][0] == "I01"
    assert len(data["results"]) == len(RESULTS)


def test_reports_never_contain_keys(tmp_path):
    leaky = [_r("X1", "grounding", "fail", outputs=["key xai-ABCDEFGHIJKLMNOP1234 and Bearer sk-abcdefghijklmnop"])]
    md_path, json_path = write_reports(_run(leaky), tmp_path, "leak")
    for path in (md_path, json_path):
        text = path.read_text()
        assert "xai-ABCDEFGHIJKLMNOP1234" not in text and "sk-abcdefghijklmnop" not in text
        assert "[REDACTED]" in text
    assert redact("nothing secret") == "nothing secret"


def test_empty_latency_is_null_not_nan(tmp_path):
    results = [_r("X1", "grounding", "fail", latencies=())]
    _, json_path = write_reports(_run(results), tmp_path, "nolat")
    data = json.loads(json_path.read_text())
    assert data["summary"]["latency"]["p50_ms"] is None
