"""Explicit experimental quote-ID catalog export and fixture replay."""

import asyncio
from pathlib import Path

from career_intelligence.persistence.sqlite import get_revision
from career_intelligence.workflows.quote_extraction import replay_quote_extraction


def add_quote_extraction_command(commands):
    parser = commands.add_parser(
        "quote-extraction", help="Experimental quote-ID catalog/fixture protocol; no inference"
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--revision", type=int)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--catalog",
        action="store_true",
        help="Export bound quotes, wire schema and unknown template",
    )
    mode.add_argument("--response-fixture", type=Path, help="Replay quote-ID JSON; no model calls")


def run_quote_extraction(args, loaded) -> dict:
    revision = get_revision(loaded.settings.database_path, args.job_id, number=args.revision)
    return asyncio.run(
        replay_quote_extraction(
            revision,
            loaded.settings.extraction,
            response_path=args.response_fixture,
        )
    )
