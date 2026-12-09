"""The federated-gateway command: Django's management commands, plus `serve`."""

import os
import sys
from collections.abc import Sequence


def serve(args: Sequence[str]) -> None:
    """Run the app under gunicorn. Extra arguments go to gunicorn and override the defaults."""
    from gunicorn.app.wsgiapp import run

    sys.argv = [
        "gunicorn",
        "federated_gateway.wsgi:application",
        "--bind",
        os.environ.get("GATEWAY_BIND", "0.0.0.0:8000"),
        "--workers",
        os.environ.get("GATEWAY_WORKERS", "3"),
        "--timeout",
        "60",
        "--access-logfile",
        "-",
        # The app runs behind a TLS-terminating proxy, whose X-Forwarded-* headers it trusts.
        "--forwarded-allow-ips",
        os.environ.get("FORWARDED_ALLOW_IPS", "*"),
        *args,
    ]
    run()


def main(argv: Sequence[str] | None = None) -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "federated_gateway.settings")
    args = list(sys.argv if argv is None else argv)
    if len(args) > 1 and args[1] == "serve":
        serve(args[2:])
        return
    from django.core.management import execute_from_command_line

    execute_from_command_line(args)
