import sys

import pytest

from federated_gateway import cli


def test_serve_runs_gunicorn_with_defaults_and_overrides(monkeypatch):
    seen: dict[str, list[str]] = {}
    monkeypatch.setattr("gunicorn.app.wsgiapp.run", lambda: seen.setdefault("argv", sys.argv))
    monkeypatch.setenv("GATEWAY_BIND", "127.0.0.1:9000")
    monkeypatch.setattr(sys, "argv", sys.argv)
    cli.main(["federated-gateway", "serve", "--workers", "1"])
    argv = seen["argv"]
    assert argv[1] == "federated_gateway.wsgi:application"
    assert argv[argv.index("--bind") + 1] == "127.0.0.1:9000"
    # gunicorn applies the last value given, so the caller's --workers wins.
    assert argv[-2:] == ["--workers", "1"]


def test_other_commands_go_to_django(capsys):
    cli.main(["federated-gateway", "check"])
    assert "no issues" in capsys.readouterr().out


def test_unknown_command_fails():
    with pytest.raises(SystemExit):
        cli.main(["federated-gateway", "no-such-command"])
