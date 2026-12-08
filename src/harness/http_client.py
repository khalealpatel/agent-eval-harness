"""Tiny OpenAI-compatible chat-completions client (stdlib only).

Works with any server that implements ``POST {base_url}/chat/completions``:
xAI, OpenAI, OpenRouter, Together, vLLM, Ollama's OpenAI endpoint, etc.
"""

from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from . import __version__

RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


def ssl_context() -> ssl.SSLContext:
    """Verified TLS context. Uses certifi's CA bundle when installed.

    python.org builds of Python on macOS ship without system root certificates,
    so plain urllib fails with CERTIFICATE_VERIFY_FAILED there. Verification is
    never disabled.
    """
    try:
        import certifi
    except ImportError:
        return ssl.create_default_context()
    return ssl.create_default_context(cafile=certifi.where())


class ChatError(RuntimeError):
    pass


class ChatClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float = 60.0,
        max_retries: int = 3,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._sleep = sleep
        self._ssl = ssl_context()

    def __repr__(self) -> str:  # never print the key
        return f"ChatClient(base_url={self.base_url!r}, model={self.model!r})"

    def _payload(self, messages: List[Dict[str, str]]) -> bytes:
        body: Dict[str, Any] = {"model": self.model, "messages": messages}
        if self.temperature is not None:
            body["temperature"] = self.temperature
        if self.max_tokens is not None:
            body["max_tokens"] = self.max_tokens
        return json.dumps(body).encode("utf-8")

    def complete(self, messages: List[Dict[str, str]]) -> str:
        url = f"{self.base_url}/chat/completions"
        data = self._payload(messages)
        last_error = "unknown error"
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(
                url,
                data=data,
                method="POST",
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": f"agent-eval-harness/{__version__}",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout, context=self._ssl) as resp:
                    return _extract_text(json.loads(resp.read().decode("utf-8")))
            except urllib.error.HTTPError as exc:
                body = exc.read().decode("utf-8", "replace")[:300]
                last_error = f"HTTP {exc.code}: {body}"
                if exc.code not in RETRY_STATUS:
                    raise ChatError(last_error) from None
                delay = _retry_after(exc.headers.get("Retry-After"), attempt)
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                last_error = f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"
                delay = _retry_after(None, attempt)
            if attempt < self.max_retries:
                self._sleep(delay)
        raise ChatError(f"gave up after {self.max_retries + 1} attempts: {last_error}")


def _retry_after(header: Optional[str], attempt: int) -> float:
    if header:
        try:
            return min(float(header), 30.0)
        except ValueError:
            pass
    return min(2.0**attempt, 30.0)


def _extract_text(payload: Dict[str, Any]) -> str:
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ChatError(f"unexpected response shape: {str(payload)[:300]}") from None
    if isinstance(content, list):  # some servers return content parts
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    return (content or "").strip()
