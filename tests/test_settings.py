"""Production settings refuse to start without secrets and pass Django's deploy check."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PROD_ENV = {
    "DJANGO_DEBUG": "false",
    "DJANGO_SECRET_KEY": "test-only-7Hq2vLx9Pz4Rk8Wm3Nb6Tj1Yc5Gd0Fs-not-a-real-secret",
    "ANONYMIZATION_KEY": "test-anonymization-key",
    "DJANGO_ALLOWED_HOSTS": "api.example.com",
    "DATABASE_URL": "postgres://gateway:gateway@localhost:55432/gateway",
    "GATEWAY_CONFIG_PATH": "federated_gateway/examples/healthcare.yaml",
}


def run_manage(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    # Drop the test-only overrides pytest-env sets, so the check sees production defaults.
    base = {
        k: v for k, v in os.environ.items() if not k.startswith("DJANGO_") and k not in PROD_ENV
    }
    return subprocess.run(
        [sys.executable, "manage.py", *args],
        cwd=ROOT,
        env={**base, **env},
        capture_output=True,
        text=True,
        check=False,
    )


def test_deploy_check_passes():
    result = run_manage(PROD_ENV, "check", "--deploy", "--fail-level", "WARNING")
    assert result.returncode == 0, result.stderr


def test_missing_secret_key_fails():
    env = {k: v for k, v in PROD_ENV.items() if k != "DJANGO_SECRET_KEY"}
    result = run_manage(env, "check")
    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY" in result.stderr
