from harness.cases import Case
from harness.runner import run


class EchoAgent:
    name = "echo"
    model = None

    def respond(self, message):
        if "boom" in message:
            raise RuntimeError("upstream 500")
        return "Check-in is 3 PM." if "check" in message.lower() else "I don't know."


def _case(**kw):
    base = dict(id="X1", category="grounding", expected="x", input="What time is check-in?",
                rubric={"must_include": [{"label": "3 PM", "any": ["3 pm"]}]})
    base.update(kw)
    return Case(**base)


def test_run_scores_each_case_and_records_latency():
    cases = [
        _case(),
        _case(id="X2", input="boom", rubric={"must_include": ["anything"]}),
        Case(id="C1", category="consistency", expected="x", variants=["check-in?", "Check in time?", "arrival?"],
             consistency={"expected": "3pm", "values": {"3pm": ["3 pm"]}}),
        Case(id="L1", category="latency", expected="fast", input="check-in?", budget_ms=5000, repeat=3),
    ]
    result = run(EchoAgent(), cases)
    by_id = {r.id: r for r in result.results}
    assert by_id["X1"].verdict == "pass"
    assert by_id["X2"].verdict == "fail" and "agent error" in by_id["X2"].reason
    assert by_id["C1"].verdict == "partial"
    assert by_id["L1"].verdict == "pass" and len(by_id["L1"].latencies_ms) == 3
    assert len(result.all_latencies_ms) == 1 + 3 + 3
