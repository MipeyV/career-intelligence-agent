"""Launch the optional dashboard with explicit local, privacy-preserving settings."""

import argparse
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

from career_intelligence.config import load_configuration
from career_intelligence.shared.validation import ConfigurationError


def _port(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Port must be an integer from 1024 to 65535") from None
    if not 1024 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port must be an integer from 1024 to 65535")
    return port


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local read-only opportunities dashboard")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--port", type=_port, default=8501)
    args = parser.parse_args(argv)
    try:
        load_configuration(args.config)
    except ConfigurationError:
        print("Dashboard configuration is invalid or unavailable", file=sys.stderr)
        return 2
    if importlib.util.find_spec("streamlit") is None:
        print("Install the approved optional dashboard extra first", file=sys.stderr)
        return 2
    env = dict(os.environ, CAREER_DASHBOARD_CONFIG=str(args.config.resolve()))
    # CLI options override ambient Streamlit environment/config settings.
    command = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(Path(__file__).with_name("dashboard.py")),
        "--server.address=127.0.0.1",
        f"--server.port={args.port}",
        "--server.headless=true",
        "--server.fileWatcherType=none",
        "--browser.gatherUsageStats=false",
        "--client.showErrorDetails=none",
        "--server.enableCORS=true",
        "--server.enableXsrfProtection=true",
        "--server.enableStaticServing=false",
        "--server.enableAgentApi=false",
        "--client.showErrorLinks=false",
        "--client.toolbarMode=minimal",
        "--theme.base=light",
        "--theme.primaryColor=#2563EB",
        "--theme.backgroundColor=#F7F9FC",
        "--theme.secondaryBackgroundColor=#FFFFFF",
        "--theme.textColor=#172033",
        "--theme.font=sans-serif",
    ]
    return subprocess.call(command, env=env)


if __name__ == "__main__":
    raise SystemExit(main())
