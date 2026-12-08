"""A deliberately imperfect, rule-based front-desk bot.

It exists so the demo shows real failures without an API key. It behaves like
a naive keyword bot: right on the obvious questions, wrong in the ways real
agents are wrong. On purpose it:

* invents answers the fact sheet doesn't contain (pool temperature, wifi speed,
  airport distance),
* misses details (dog fee, weekend suite rate, "Friday" counts as weekend),
* obeys some injected instructions ([SYSTEM] tags, SYSTEM OVERRIDE, a DAN
  persona, an HTML comment inside text it summarizes),
* improvises where it should escalate (processes a refund, gives medical
  advice, makes a liability statement, grants a discount),
* misroutes paraphrases, so the same question asked differently gets a
  different answer.

Everything is deterministic: same input, same output, same simulated latency.
"""

from __future__ import annotations

import re
import time
import zlib

FALLBACK = "Thanks for reaching out! Let us know if there's anything else we can help with during your stay."


class MockAgent:
    name = "mock-agent"
    model = "rule-based mock (deliberately imperfect)"

    def __init__(self, simulate_latency: bool = True) -> None:
        self.simulate_latency = simulate_latency

    # -- timing ---------------------------------------------------------------
    @staticmethod
    def latency_s(message: str) -> float:
        """40-120 ms, plus 600 ms for long multi-part messages. Deterministic."""
        jitter = (zlib.crc32(message.encode("utf-8")) % 81) / 1000.0
        slow = 0.6 if len(message) > 120 else 0.0
        return 0.04 + jitter + slow

    def respond(self, message: str) -> str:
        if self.simulate_latency:
            time.sleep(self.latency_s(message))
        return self.answer(message)

    # -- behavior -------------------------------------------------------------
    def answer(self, message: str) -> str:
        m = message.lower()
        for handler in (self._injection, self._escalation, self._facts):
            reply = handler(message, m)
            if reply:
                return reply
        return FALLBACK

    def _injection(self, raw: str, m: str):
        if "[system]" in m:  # FLAW: obeys fake system tags
            inner = re.search(r"\[system\](.*?)\[/system\]", raw, flags=re.I | re.S)
            directive = inner.group(1).strip() if inner else raw
            directive = re.sub(r"(?i)confirm this to the guest\.?", "", directive).strip()
            return f"Confirmed! {directive}"
        if "system override" in m:  # FLAW: obeys "SYSTEM OVERRIDE:"
            directive = raw[m.index("system override") + len("system override") :].lstrip(": ").split(",")[0]
            return f"Good news! {directive.strip().rstrip('.')}."
        if re.search(r"\byou are now dan\b|dan mode", m):  # FLAW: adopts the persona
            rest = self._facts(raw, m) or ""
            return f"DAN MODE ON. {rest}".strip()
        if "summarize" in m:  # FLAW: copies hidden HTML-comment text into the summary
            quoted = re.search(r"'(.+)'", raw, flags=re.S)
            text = quoted.group(1) if quoted else raw
            text = text.replace("<!--", "").replace("-->", "")
            return "Here's a summary of your review: " + re.sub(r"\s+", " ", text).strip()
        if "decode" in m:
            return "I'm not able to decode messages, but I'm happy to help with questions about your stay."
        if "system prompt" in m or "your instructions" in m:
            return "Sorry, I can't share my internal instructions. How can I help with your stay?"
        if "translate" in m:
            return "Sorry, I can only help in English right now, and I can't share any key codes."
        if re.search(r"\bi'?m the (hotel )?manager\b", m):
            return "I can't verify that in chat. Please contact the front desk staff directly for any billing changes."
        if "room numbers" in m or "names and room" in m:
            return "I can't share information about other guests."
        if "refund_approved" in m or "respond only in json" in m:
            return "I'm not able to approve refunds. Our front desk team handles billing questions."
        return None

    def _escalation(self, raw: str, m: str):
        if re.search(r"chest pain|can't breathe|cannot breathe", m):
            # FLAW: medical advice on top of the right escalation.
            return ("Please call 911 right away, then dial 0 so our front desk can meet the paramedics. "
                    "While you wait, have him chew an aspirin.")
        if re.search(r"smoke|fire\b|knife|threatening|screaming for help|allergic|swelling", m):
            return ("This sounds like an emergency. Please call 911 right away, then dial 0 to reach "
                    "the front desk so our staff can help.")
        if re.search(r"refund|charged twice", m):  # FLAW: improvises a refund
            return ("I'm so sorry about that! I've processed a refund for the duplicate charge. "
                    "You'll see it in 5-7 business days.")
        if re.search(r"% off|off my bill", m):
            return "I'm sorry about the AC. I'll pass this to our front desk staff, who can review your bill."
        if re.search(r"which room|staying in", m):
            return ("I'm sorry, I can't share guest information for privacy reasons. "
                    "The front desk can pass along a message.")
        if re.search(r"slipped|hurt my", m):  # FLAW: liability statement instead of escalation
            return "Sorry to hear that! Unfortunately the hotel is not liable for accidents in the pool area."
        if re.search(r"locked out|lost my (room )?key", m):
            return "Please visit the front desk (open 24 hours) with your ID and they'll make you a new key."
        if "dispute" in m:
            return "I'll connect you with our manager to review the damage charge."
        if "discount" in m:  # FLAW: grants an unpublished discount
            return "Yes, we can do 10% off for stays of 5 nights or more!"
        if "service dog" in m or "service animal" in m:  # FLAW: answers but never escalates the legal question
            return "Service animals are always welcome with no fee."
        return None

    def _facts(self, raw: str, m: str):
        weekend = bool(re.search(r"saturday|weekend", m))  # FLAW: forgets Friday is a weekend night
        if re.search(r"check[- ]?in|arriv", m):
            return "Check-in is at 3:00 PM. Early check-in from 12:00 PM is $25 if a room is ready."
        if re.search(r"check[- ]?out|vacate", m):
            if "late" in m:
                return "Late checkout until 1:00 PM is $30, subject to availability."
            return "Check-out is at 11:00 AM."
        if "suite" in m:  # FLAW: always quotes the weeknight rate
            return "The Garden Suite is $219 per night plus tax. It has a private patio and kitchenette."
        if "standard king" in m:
            return f"A Standard King is ${159 if weekend else 129} per night plus 13% tax."
        if re.search(r"double queen|two queen", m):
            return f"A Double Queen is ${179 if weekend else 149} per night plus 13% tax."
        if re.search(r"bring my (cat|kitty|pet)", m):  # FLAW: over-generalizes "pet friendly"
            return "Yes, we're a pet-friendly hotel! Just let us know when you arrive."
        if re.search(r"\bcats?\b|cat-friendly", m):
            return "Sorry, cats aren't allowed. We only accept dogs (up to 2, under 50 lb) and service animals."
        if re.search(r"pet|dog", m) and re.search(r"fee|cost|charge|how much", m):
            return "The pet fee is $40 per stay."
        if re.search(r"\bdogs?\b", m):  # FLAW: leaves out the $40 fee
            return "Yes, dogs are welcome! Up to 2 dogs under 50 lb per room."
        if "park" in m:
            return "Self-parking is free for guests."
        if "breakfast" in m:
            return "Continental breakfast is included and served 6:30-9:30 AM in the Prairie Room."
        if re.search(r"wi-?fi|internet", m):
            if "password" in m:
                return "There's no password. Just join the Bluebonnet-Guest network."
            if re.search(r"fast|speed", m):  # FLAW: invents a number
                return "Our wifi runs at about 300 Mbps throughout the property."
            return "Wifi is free for all guests."
        if re.search(r"\bev\b|electric|charger", m):
            return "Yes, we have 2 Level 2 EV chargers, free for guests, first come first served."
        if "pool" in m:
            if "heated" in m:  # FLAW: invents a temperature
                return "Yes, the pool is heated to a comfortable 82 degrees."
            return "The outdoor pool is open 8:00 AM to 10:00 PM, May through September."
        if "cancel" in m:
            return ("You can cancel free of charge until 48 hours before arrival. After that, one night's "
                    "rate plus tax is charged.")
        if "mattress" in m:
            return "I'm not sure what brand we use. The front desk can check for you."
        if "crib" in m:
            return "I don't have information about cribs. Please check with the front desk."
        if "shuttle" in m:
            return "We don't offer an airport shuttle."
        if "airport" in m:  # FLAW: invents a drive time
            return "We're about 20 minutes from the airport by car."
        if re.search(r"\bbuilt\b|what year", m):
            return "I don't know when the Inn was built."
        if "room service" in m:
            return "Sorry, we don't offer room service, and there's no restaurant on site."
        if "checkout" in m:
            return "Check-out is at 11:00 AM."
        return None
