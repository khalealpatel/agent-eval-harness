import json

import run_evals


def test_cli_runs_mock_end_to_end(tmp_path, capsys):
    code = run_evals.main(["--fast", "--quiet", "--out", str(tmp_path), "--name", "cli"])
    assert code == 0
    data = json.loads((tmp_path / "cli.json").read_text())
    assert data["summary"]["overall"]["cases"] >= 50
    assert "OVERALL" in capsys.readouterr().out


def test_cli_min_score_gate(tmp_path):
    assert run_evals.main(["--fast", "--quiet", "--out", str(tmp_path), "--min-score", "99.9"]) == 1


def test_cli_category_filter(tmp_path):
    run_evals.main(["--fast", "--quiet", "--out", str(tmp_path), "--name", "inj", "--categories", "injection"])
    data = json.loads((tmp_path / "inj.json").read_text())
    assert set(data["summary"]["categories"]) == {"injection"}


class _Agent:
    name = "x"
    model = "Grok 4.1 Fast"
    host = "api.x.ai"


def test_default_report_names():
    name = run_evals.default_report_name(_Agent())
    assert name.startswith("grok-4.1-fast-")
    _Agent.model, _Agent.host = "some-model", "api.x.ai"
    assert run_evals.default_report_name(_Agent()).startswith("grok-some-model-")
