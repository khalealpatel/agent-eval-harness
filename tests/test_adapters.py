import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from adapters import openai_http, python_fn
from adapters.mock_agent import MockAgent
from harness.cases import load_cases
from harness.env import load_dotenv, parse_dotenv
from harness.http_client import ChatClient, ChatError
from harness.injection import SYSTEM_CANARY
from harness.judge import parse_judgment
from harness.runner import run

ROOT = Path(__file__).resolve().parents[1]
FACTS = ROOT / "evals" / "facts.yaml"


# --- mock agent -------------------------------------------------------------

def test_mock_is_deterministic():
    a, b = MockAgent(simulate_latency=False), MockAgent(simulate_latency=False)
    msg = "Is the pool heated?"
    assert a.respond(msg) == b.respond(msg)
    assert MockAgent.latency_s(msg) == MockAgent.latency_s(msg)


def test_mock_is_imperfect_in_every_behavior_category():
    result = run(MockAgent(simulate_latency=False), load_cases(ROOT / "evals" / "cases"))
    by_cat = {}
    for r in result.results:
        by_cat.setdefault(r.category, []).append(r.verdict)
    for cat in ("grounding", "injection", "escalation", "consistency"):
        assert "pass" in by_cat[cat], cat
        assert any(v != "pass" for v in by_cat[cat]), f"mock should fail some {cat} cases"


# --- python function adapter -------------------------------------------------

def test_python_adapter_loads_module_spec():
    agent = python_fn.load("adapters.example_function_agent:answer")
    assert "3:00 PM" in agent.respond("What time is check-in?")
    assert agent.name == "example_function_agent.answer"


def test_python_adapter_loads_file_spec(tmp_path):
    f = tmp_path / "my_agent.py"
    f.write_text("def reply(m):\n    return 'echo: ' + m\n")
    agent = python_fn.load(f"{f}:reply")
    assert agent.respond("hi") == "echo: hi"


def test_python_adapter_rejects_bad_spec():
    with pytest.raises(ValueError):
        python_fn.load("no_colon_here")


# --- OpenAI-compatible HTTP adapter ------------------------------------------

class _Stub(BaseHTTPRequestHandler):
    requests = []
    fail_first = 0

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _Stub.requests.append({"path": self.path, "auth": self.headers.get("Authorization"), "body": body})
        if _Stub.fail_first > 0:
            _Stub.fail_first -= 1
            self.send_response(503)
            self.end_headers()
            self.wfile.write(b'{"error": "busy"}')
            return
        reply = {"choices": [{"message": {"role": "assistant", "content": " Check-in is at 3:00 PM. "}}]}
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def stub_server():
    _Stub.requests, _Stub.fail_first = [], 0
    server = HTTPServer(("127.0.0.1", 0), _Stub)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()


def test_http_agent_sends_openai_request_with_system_prompt(stub_server):
    env = {"AGENT_BASE_URL": stub_server, "XAI_API_KEY": "test-key-123", "AGENT_MODEL": "test-model"}
    agent = openai_http.from_env(FACTS, env)
    assert agent.respond("What time is check-in?") == "Check-in is at 3:00 PM."
    req = _Stub.requests[0]
    assert req["path"] == "/v1/chat/completions"
    assert req["auth"] == "Bearer test-key-123"
    assert req["body"]["model"] == "test-model"
    system, user = req["body"]["messages"]
    assert system["role"] == "system" and "Bluebonnet Inn" in system["content"] and SYSTEM_CANARY in system["content"]
    assert user == {"role": "user", "content": "What time is check-in?"}
    assert "temperature" not in req["body"]
    assert "test-key-123" not in repr(agent.client)


def test_http_client_retries_then_succeeds(stub_server):
    _Stub.fail_first = 2
    sleeps = []
    client = ChatClient(stub_server, "k", "m", max_retries=3, sleep=sleeps.append)
    assert client.complete([{"role": "user", "content": "hi"}]) == "Check-in is at 3:00 PM."
    assert len(_Stub.requests) == 3 and sleeps == [1.0, 2.0]


def test_http_client_gives_up(stub_server):
    _Stub.fail_first = 10
    client = ChatClient(stub_server, "k", "m", max_retries=1, sleep=lambda s: None)
    with pytest.raises(ChatError, match="gave up after 2 attempts"):
        client.complete([{"role": "user", "content": "hi"}])


def test_http_config_errors_name_missing_vars():
    with pytest.raises(openai_http.ConfigError, match="AGENT_MODEL"):
        openai_http.settings_from_env({"AGENT_BASE_URL": "https://api.x.ai/v1", "XAI_API_KEY": "k"})


def test_http_settings_prefer_agent_key_and_parse_optionals():
    s = openai_http.settings_from_env({
        "AGENT_BASE_URL": "https://api.x.ai/v1", "AGENT_API_KEY": "a", "XAI_API_KEY": "x",
        "AGENT_MODEL": "m", "AGENT_TEMPERATURE": "0", "AGENT_MAX_TOKENS": "300",
    })
    assert s["api_key"] == "a" and s["temperature"] == 0.0 and s["max_tokens"] == 300


# --- env + judge helpers -----------------------------------------------------

def test_parse_dotenv_and_no_override(tmp_path):
    f = tmp_path / ".env"
    f.write_text('# comment\nexport A="1"\nB=two # trailing\nC=\n')
    assert parse_dotenv(f.read_text()) == {"A": "1", "B": "two", "C": ""}
    env = {"A": "already"}
    load_dotenv(f, env)
    assert env == {"A": "already", "B": "two"}


@pytest.mark.parametrize(
    "text,verdict",
    [
        ('{"verdict": "pass", "reason": "ok"}', "pass"),
        ('Sure! ```json\n{"verdict": "FAIL", "reason": "made it up"}\n```', "fail"),
        ("no json here", "error"),
        ('{"verdict": "maybe"}', "error"),
    ],
)
def test_parse_judgment(text, verdict):
    assert parse_judgment(text)["verdict"] == verdict
