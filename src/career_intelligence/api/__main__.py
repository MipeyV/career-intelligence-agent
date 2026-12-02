"""Launch the optional workspace on loopback with explicit operator context."""

import argparse
import importlib.util
import os
import secrets
import sys
from pathlib import Path

from career_intelligence.api.catalog import catalog_missing
from career_intelligence.config import load_configuration
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.workflows.profile import ProfileEditError, editable, read_snapshot


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local Career Workspace (read-only by default)")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument(
        "--assets", required=True, type=Path, help="Trusted frontend build directory"
    )
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--edit-profile",
        action="store_true",
        help="Enable explicit private search preview/save/refilter",
    )
    args = parser.parse_args(argv)
    if not 1024 <= args.port <= 65535:
        parser.error("Port must be from 1024 to 65535")
    if importlib.util.find_spec("fastapi") is None:
        print("Install the approved optional api extra first", file=sys.stderr)
        return 2
    try:
        configuration = args.config.resolve()
        loaded = load_configuration(configuration)
        assets = args.assets.resolve()
        if not (assets / "index.html").is_file() or not (assets / "assets").is_dir():
            raise ValueError
    except (ConfigurationError, OSError, ValueError):
        print("Workspace configuration or frontend build is unavailable", file=sys.stderr)
        return 2
    if catalog_missing(loaded.settings.database_path):
        print(
            "No offers catalog exists for this configuration. Choose --config with the "
            "settings.local.yml of your existing workspace. The profile remains readable; "
            "no database was created.",
            file=sys.stderr,
        )
    if args.edit_profile:
        try:
            editable(read_snapshot(configuration), True)
        except ProfileEditError:
            print(
                "Profile editing requires a supported private workspace configuration",
                file=sys.stderr,
            )
            return 2
    os.environ["OTEL_SDK_DISABLED"] = "true"
    os.environ["OTEL_TRACES_EXPORTER"] = "none"
    os.environ["OTEL_METRICS_EXPORTER"] = "none"
    os.environ["OTEL_LOGS_EXPORTER"] = "none"
    # Optional frameworks are confined to this adapter, after help/configuration checks.
    import uvicorn

    from career_intelligence.api.app import create_app

    token = secrets.token_urlsafe(32)
    app = create_app(
        lambda: load_configuration(configuration),
        session_token=token,
        port=args.port,
        assets=assets,
        profile_config=configuration,
        edit_profile=args.edit_profile,
    )
    print(f"Open locally: http://127.0.0.1:{args.port}/#session={token}", flush=True)
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=args.port,
        access_log=False,
        proxy_headers=False,
        server_header=False,
        log_level="warning",
        ws="none",
        limit_concurrency=20,
        limit_max_requests=100000,
        timeout_keep_alive=5,
        h11_max_incomplete_event_size=8192,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
