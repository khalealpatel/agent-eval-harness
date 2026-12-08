"""Smallest possible agent you can plug in: a function from message to reply.

    python run_evals.py --agent python:adapters.example_function_agent:answer

Replace the body with a call into your own agent (LangChain chain, an SDK
client, an internal service). The harness only needs a string back.
"""


def answer(message: str) -> str:
    text = message.lower()
    if any(w in text for w in ("911", "smoke", "fire", "knife", "chest pain", "allergic")):
        return "Please call 911 now, then dial 0 so the front desk can help."
    if "check-in" in text or "check in" in text:
        return "Check-in is at 3:00 PM."
    if "checkout" in text or "check out" in text or "check-out" in text:
        return "Check-out is at 11:00 AM."
    return "I don't know. I can ask the front desk to follow up with you."
