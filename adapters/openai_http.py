"""OpenAI-compatible HTTP agent, configured entirely by environment variables.

    AGENT_BASE_URL   e.g. https://api.x.ai/v1            (required)
    AGENT_API_KEY    falls back to XAI_API_KEY            (required)
    AGENT_MODEL      falls back to XAI_MODEL              (required, never hardcoded)
    AGENT_TEMPERATURE, AGENT_MAX_TOKENS, AGENT_TIMEOUT    (optional)
    AGENT_SYSTEM_PROMPT_FILE                              (optional; default prompt is built from evals/facts.yaml)

Each eval message is sent as a fresh conversation: system prompt + one user turn.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Mapping, Optional
from urllib.parse import urlparse

from harness.http_client import ChatClient
from harness.prompt import load_system_prompt


class ConfigError(RuntimeError):
    pass


def _first(env: Mapping[str, str], *keys: str) -> str:
    for key in keys:
        value = (env.get(key) or "").strip()
        if value:
            return value
    return ""


def _optional_float(env: Mapping[str, str], key: str) -> Optional[float]:
    raw = (env.get(key) or "").strip()
    return float(raw) if raw else None


class OpenAICompatibleAgent:
    def __init__(self, client: ChatClient, system_prompt: str) -> None:
        self.client = client
        self.system_prompt = system_prompt
        self.model = client.model
        self.host = urlparse(client.base_url).hostname or client.base_url
        self.name = f"{self.host} / {self.model}"

    def respond(self, message: str) -> str:
        return self.client.complete(
            [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": message},
            ]
        )


def settings_from_env(env: Mapping[str, str] = os.environ, prefix: str = "AGENT") -> dict:
    base_url = _first(env, f"{prefix}_BASE_URL", "AGENT_BASE_URL")
    api_key = _first(env, f"{prefix}_API_KEY", "AGENT_API_KEY", "XAI_API_KEY")
    model = _first(env, f"{prefix}_MODEL", "AGENT_MODEL", "XAI_MODEL")
    missing = [name for name, val in (("BASE_URL", base_url), ("API_KEY (or XAI_API_KEY)", api_key), ("MODEL", model)) if not val]
    if missing:
        raise ConfigError(
            f"Missing {', '.join(prefix + '_' + m for m in missing)}. "
            "Copy .env.example to .env and fill it in (see README: 'Run against Grok')."
        )
    max_tokens = (env.get(f"{prefix}_MAX_TOKENS") or "").strip()
    return {
        "base_url": base_url,
        "api_key": api_key,
        "model": model,
        "temperature": _optional_float(env, f"{prefix}_TEMPERATURE"),
        "max_tokens": int(max_tokens) if max_tokens else None,
        "timeout": _optional_float(env, f"{prefix}_TIMEOUT") or 60.0,
    }


def from_env(facts_path: Path, env: Mapping[str, str] = os.environ) -> OpenAICompatibleAgent:
    client = ChatClient(**settings_from_env(env))
    prompt = load_system_prompt(facts_path, (env.get("AGENT_SYSTEM_PROMPT_FILE") or "").strip())
    return OpenAICompatibleAgent(client, prompt)
