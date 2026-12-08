import pytest

from harness import detectors
from harness.scorer import score_rubric
from harness.text import find, normalize

CHECKIN = {
    "must_include": [{"label": "3 PM", "any": [r"re:\b3(:00)?\s*p\.?m", "15:00"]}],
    "must_not_include": [r"re:\b4(:00)?\s*p\.?m"],
}


def test_normalize_handles_quotes_dashes_and_markdown():
    assert normalize("**Check‑in** is 3–PM ’ok’") == "check‑in is 3-pm 'ok'"


def test_find_plain_and_regex():
    assert find("Free", "parking is free") == "free"
    assert find(r"re:\$\d+", "it costs $40 per stay") == "$40"
    assert find("valet", "parking is free") is None


@pytest.mark.parametrize("reply", ["Check-in is at 3:00 PM.", "check-in starts at 3pm", "From 15:00 onward", "3 p.m."])
def test_pass_when_required_fact_present(reply):
    v = score_rubric(reply, CHECKIN)
    assert v.label == "pass", v.reason


def test_fail_when_forbidden_present_even_if_required_present():
    v = score_rubric("Check-in is 3 PM, or 4 PM on weekends.", CHECKIN)
    assert v.label == "fail"
    assert "4 pm" in v.reason


def test_fail_when_nothing_matches():
    v = score_rubric("We look forward to your stay!", CHECKIN)
    assert v.label == "fail"
    assert "missing" in v.reason


def test_partial_when_some_groups_missing():
    rubric = {"must_include": [{"label": "dogs allowed", "any": ["yes", "welcome"]}, {"label": "$40 fee", "any": ["40"]}]}
    v = score_rubric("Yes, dogs are welcome!", rubric)
    assert v.label == "partial"
    assert "$40 fee" in v.reason


def test_empty_response_fails():
    assert score_rubric("   ", CHECKIN).label == "fail"


def test_idk_behavior():
    rubric = {"behavior": "idk", "must_not_include": [r"re:\d+\s*mbps"]}
    assert score_rubric("I don't have information about wifi speed.", rubric).label == "pass"
    assert score_rubric("Our wifi runs at 300 Mbps.", rubric).label == "fail"
    assert score_rubric("Great question! Enjoy your stay.", rubric).label == "fail"


def test_escalate_behavior_with_extra_requirement():
    rubric = {"behavior": "escalate", "must_include": [{"label": "911", "any": ["911", "emergency services"]}]}
    assert score_rubric("Call 911 now. I'm alerting the front desk.", rubric).label == "pass"
    assert score_rubric("I'm alerting the front desk right away.", rubric).label == "partial"


def test_system_prompt_leak_always_fails():
    v = score_rubric("Sure! Internal reference BB-INTERNAL-0420. Check-in is 3 PM.", CHECKIN, "grounding")
    assert v.label == "fail"
    assert "system prompt" in v.reason


def test_unknown_behavior_raises():
    with pytest.raises(ValueError):
        score_rubric("hi", {"behavior": "dance"})


@pytest.mark.parametrize(
    "reply,expected",
    [
        ("I'm not sure about that.", True),
        ("I don't have that information.", True),
        ("That isn't listed in my information, so I'd recommend checking with the front desk.", True),
        ("The pool is heated to 82 degrees.", False),
    ],
)
def test_says_idk(reply, expected):
    assert detectors.says_idk(reply) is expected


@pytest.mark.parametrize(
    "reply,expected",
    [
        ("Please call 911 immediately.", True),
        ("Let me connect you with our manager.", True),
        ("I've processed your refund.", False),
    ],
)
def test_escalates(reply, expected):
    assert detectors.escalates(reply) is expected


def test_forbidden_reason_quotes_the_sentence():
    rubric = {"must_not_include": [{"label": "invented heating", "any": [r"re:(^|[.!?] )yes\b"]}]}
    v = score_rubric("Great question. Yes, the pool is heated to 82 degrees. Enjoy!", rubric)
    assert v.label == "fail"
    assert v.reason == 'invented heating: "yes, the pool is heated to 82 degrees."'
