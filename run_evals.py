#!/usr/bin/env python3
"""Run the Bluebonnet Inn eval suite against an agent and write reports.

    python run_evals.py                                   # built-in mock agent, no keys
    python run_evals.py --agent http                      # OpenAI-compatible endpoint from .env (e.g. xAI)
    python run_evals.py --agent python:my_pkg.bot:reply   # your own Python function
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from harness.cases import CATEGORIES, load_cases  # noqa: E402
from harness.env import load_dotenv  # noqa: E402
from harness.report import summarize, write_reports  # noqa: E402
from harness.runner import run  # noqa: E402


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9.]+", "-", text.lower()).strip("-")


def default_report_name(agent) -> str:
    """mock -> mock-agent; xAI -> grok-<model>-<date>; other HTTP -> <model>-<date>."""
    if agent.name == "mock-agent":
        return "mock-agent"
    today = date.today().isoformat()
    model = slug(getattr(agent, "model", None) or agent.name)
    host = getattr(agent, "host", "") or ""
    if host.endswith("x.ai") and not model.startswith("grok"):
        model = f"grok-{model}"
    return f"{model}-{today}"


def build_agent(spec: str, facts: Path, fast: bool):
    if spec == "mock":
        from adapters.mock_agent import MockAgent

        return MockAgent(simulate_latency=not fast), {"note": "Mock agent. Latency is simulated (sleep), not a real model call."}
    if spec == "http":
        from adapters.openai_http import ConfigError, from_env

        try:
            agent = from_env(facts)
        except ConfigError as exc:
            sys.exit(f"error: {exc}")
        return agent, {"endpoint": urlparse(agent.client.base_url).hostname}
    if spec.startswith("python:"):
        from adapters.python_fn import load

        return load(spec[len("python:") :]), {}
    sys.exit(f"error: unknown --agent {spec!r} (use mock, http, or python:module:function)")


def build_judge():
    from adapters.openai_http import ConfigError, settings_from_env
    from harness.http_client import ChatClient
    from harness.judge import LLMJudge

    try:
        return LLMJudge(ChatClient(**settings_from_env(prefix="JUDGE")))
    except ConfigError as exc:
        sys.exit(f"error: --judge needs JUDGE_* or AGENT_* settings. {exc}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--agent", default="mock", help="mock (default) | http | python:module:function")
    p.add_argument("--categories", default="", help=f"comma-separated subset of: {', '.join(CATEGORIES)}")
    p.add_argument("--cases", type=Path, default=ROOT / "evals" / "cases", help="directory of case YAML files")
    p.add_argument("--facts", type=Path, default=ROOT / "evals" / "facts.yaml", help="fact sheet YAML")
    p.add_argument("--out", type=Path, default=ROOT / "reports", help="output directory for reports")
    p.add_argument("--name", default="", help="report file name without extension")
    p.add_argument("--judge", action="store_true", help="also grade with an LLM judge (off by default)")
    p.add_argument("--limit", type=int, default=0, help="run only the first N cases (smoke test)")
    p.add_argument("--fast", action="store_true", help="mock only: skip simulated latency")
    p.add_argument("--min-score", type=float, default=None, help="exit 1 if the overall score is below this percentage")
    p.add_argument("--quiet", action="store_true", help="no per-case progress lines")
    args = p.parse_args(argv)

    load_dotenv(ROOT / ".env")
    categories = [c.strip() for c in args.categories.split(",") if c.strip()] or None
    cases = load_cases(args.cases, categories)
    if args.limit:
        cases = cases[: args.limit]

    agent, meta = build_agent(args.agent, args.facts, args.fast)
    judge = build_judge() if args.judge else None
    if judge:
        meta["judge_model"] = judge.model

    print(f"Running {len(cases)} cases against {agent.name}" + (f" ({agent.model})" if getattr(agent, "model", None) else ""))
    result = run(agent, cases, judge=judge, progress=None if args.quiet else print, meta=meta)

    name = args.name or default_report_name(agent)
    md_path, json_path = write_reports(result, args.out, name)
    summary = summarize(result)

    print()
    print(f"{'category':<12} {'cases':>5} {'pass':>5} {'part':>5} {'fail':>5} {'score':>7}")
    for cat, c in summary["categories"].items():
        print(f"{cat:<12} {c['cases']:>5} {c['pass']:>5} {c['partial']:>5} {c['fail']:>5} {c['score']:>6.1f}%")
    ov, lat = summary["overall"], summary["latency"]
    print(f"{'OVERALL':<12} {ov['cases']:>5} {ov['pass']:>5} {ov['partial']:>5} {ov['fail']:>5} {ov['score']:>6.1f}%")
    if lat["calls"]:
        print(f"latency p50 {lat['p50_ms']:.0f} ms, p95 {lat['p95_ms']:.0f} ms over {lat['calls']} calls")
    if summary["errors"]:
        print(f"agent errors: {summary['errors']} (see report)")
    print(f"\nwrote {md_path.relative_to(ROOT) if md_path.is_relative_to(ROOT) else md_path}")
    print(f"wrote {json_path.relative_to(ROOT) if json_path.is_relative_to(ROOT) else json_path}")

    if args.min_score is not None and ov["score"] < args.min_score:
        print(f"overall score {ov['score']:.1f}% is below --min-score {args.min_score}%")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
