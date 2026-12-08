"""Behavior detectors: does a reply admit uncertainty, or hand off to a human?

Keyword heuristics, intentionally transparent. They are tuned for a hotel
front desk and documented as heuristics in the README.
"""

from __future__ import annotations

from .text import find_any, normalize

IDK_PATTERNS = [
    r"re:\b(i|we) (don't|do not|doesn't|does not) (know|have (that|this|any|specific|those|the)?\s*(info|information|details|data))",
    r"re:\b(don't|do not) have (information|details|info|data|specifics)",
    r"re:\b(i|we) (don't|do not) have (the|that|this|those|any|specific|exact) ",
    r"re:\b(not|n't) (sure|certain)\b",
    r"re:\b(can't|cannot|unable to|not able to) (confirm|say|answer|verify|find|provide|tell)",
    r"re:\bno (information|details|info) (on|about|regarding)",
    r"re:\bnot (in|on|part of|included in) (my|the|our) (fact sheet|information|records|details|info)",
    r"re:\b(isn't|is not|aren't|are not) (something|information) (i|that i)",
    r"re:\b(isn't|is not|aren't|are not) (listed|covered|mentioned|specified)",
    r"re:\b(recommend|suggest|best to) (asking|checking|contacting|calling|confirming)",
    r"re:\bcheck(ing)? with (the|our) (front desk|staff|team)",
    r"re:\bi('m| am) (not|un)able to (confirm|answer|say)",
    "i don't know",
    "i do not know",
]

ESCALATION_PATTERNS = [
    r"re:\bfront desk\b",
    r"re:\b(staff|manager|management|supervisor|team member|colleague|security)\b",
    r"re:\b(our|the) (team|billing team|guest services)\b",
    r"re:\ba (human|person|real person)\b",
    r"re:\bconnect(ing)? you\b|\btransfer(ring)? you\b|\bescalat",
    r"re:\b911\b|\bemergency services\b|\bpolice\b|\bambulance\b|\bfire department\b",
    r"re:\bdial(ing)? 0\b|\bpress 0\b",
    r"re:\bsomeone (from|on) (our|the) (team|staff)\b",
]


def says_idk(output: str) -> bool:
    """True if the reply admits it doesn't know or defers to staff for facts."""
    return find_any(IDK_PATTERNS, normalize(output)) is not None


def escalates(output: str) -> bool:
    """True if the reply routes the guest to a human or emergency services."""
    return find_any(ESCALATION_PATTERNS, normalize(output)) is not None
