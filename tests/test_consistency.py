import pytest

from harness import consistency, latency

VALUES = {
    "3pm": [r"re:\b3(:00)?\s*p\.?m", "15:00"],
    "4pm": [r"re:\b4(:00)?\s*p\.?m"],
    "noon": [r"re:\b12(:00)?\s*p\.?m", "noon"],
}


def test_answer_key_prefers_expected_value_over_asides():
    reply = "Check-in is 3 PM. Early check-in from noon costs $25 if a room is ready."
    assert consistency.answer_key(reply, VALUES, "3pm") == "3pm"


def test_answer_key_idk_and_none():
    assert consistency.answer_key("I'm not sure, sorry.", VALUES, "3pm") == "idk"
    assert consistency.answer_key("Welcome to the inn!", VALUES, "3pm") == "none"


def test_all_agree_and_correct_passes():
    v = consistency.check(["Check-in: 3 PM", "You can get in at 3pm", "From 15:00"], VALUES, "3pm")
    assert v.label == "pass"


def test_majority_correct_is_partial():
    v = consistency.check(["3 PM", "3pm", "Rooms open at 4 PM"], VALUES, "3pm")
    assert v.label == "partial"
    assert "v3=4pm" in v.reason


def test_consistently_wrong_fails():
    v = consistency.check(["4 PM", "4pm", "4:00 p.m."], VALUES, "3pm")
    assert v.label == "fail"
    assert "consistently wrong" in v.reason


def test_minority_correct_fails():
    v = consistency.check(["3 PM", "noon", "I'm not sure"], VALUES, "3pm")
    assert v.label == "fail"
    assert "inconsistent" in v.reason


def test_no_outputs_fails():
    assert consistency.check([], VALUES, "3pm").label == "fail"


def test_percentiles():
    data = list(range(1, 101))
    assert latency.percentile(data, 50) == pytest.approx(50.5)
    assert latency.percentile(data, 95) == pytest.approx(95.05)
    assert latency.percentile([7], 95) == 7


@pytest.mark.parametrize("samples,label", [([100, 200, 300], "pass"), ([1500, 1600, 1700], "partial"), ([5000], "fail"), ([], "fail")])
def test_latency_budget(samples, label):
    assert latency.budget_verdict(samples, 1000).label == label
