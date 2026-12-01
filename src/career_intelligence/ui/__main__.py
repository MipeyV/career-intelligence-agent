"""Launch the optional dashboard with explicit local, privacy-preserving settings."""

import argparse
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

from career_intelligence.config import load_configuration
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.workflows.profile import (
    ProfileEditError,
    editable,
    initialize_workspace,
    read_snapshot,
)


def _port(value):
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("Port must be an integer from 1024 to 65535") from None
    if not 1024 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port must be an integer from 1024 to 65535")
    return port


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Local opportunities dashboard and private profile editor"
    )
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--port", type=_port, default=8501)
    parser.add_argument(
        "--init-workspace", type=Path, help="Create a new private .local directory, then exit"
    )
    parser.add_argument(
        "--edit-profile", action="store_true", help="Enable explicit private profile preview/save"
    )
    args = parser.parse_args(argv)
    try:
        load_configuration(args.config)
    except ConfigurationError:
        print("Dashboard configuration is invalid or unavailable", file=sys.stderr)
        return 2
    try:
        if args.init_workspace:
            path = initialize_workspace(args.config, args.init_workspace)
            print(f"Private workspace prepared: {path}")
            return 0
        if args.edit_profile:
            editable(read_snapshot(args.config), True)
    except ProfileEditError as exc:
        print(f"Profile operation failed: {exc.code}", file=sys.stderr)
        return 2
    if importlib.util.find_spec("streamlit") is None:
        print("Install the approved optional dashboard extra first", file=sys.stderr)
        return 2
    env = dict(
        os.environ,
        CAREER_DASHBOARD_CONFIG=str(args.config.resolve()),
        CAREER_DASHBOARD_EDIT_PROFILE="1" if args.edit_profile else "0",
    )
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
        "--client.toolbarMode=viewer",
        "--theme.light.primaryColor=#2563EB",
        "--theme.light.backgroundColor=#F7F9FC",
        "--theme.light.secondaryBackgroundColor=#FFFFFF",
        "--theme.light.textColor=#172033",
        "--theme.dark.primaryColor=#60A5FA",
        "--theme.dark.backgroundColor=#101827",
        "--theme.dark.secondaryBackgroundColor=#1C283B",
        "--theme.dark.textColor=#E8EEF7",
        "--theme.font=sans-serif",
    ]
    return subprocess.call(command, env=env)


if __name__ == "__main__":
    raise SystemExit(main())
