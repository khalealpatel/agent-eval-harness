"""The one interface the harness needs from an agent."""

from __future__ import annotations

from typing import Optional, Protocol, runtime_checkable


@runtime_checkable
class Agent(Protocol):
    """A single-turn agent: one guest message in, one reply out.

    ``name`` labels the report. ``model`` is optional metadata (shown in the
    report header when present).
    """

    name: str
    model: Optional[str]

    def respond(self, message: str) -> str:  # pragma: no cover - protocol
        ...
