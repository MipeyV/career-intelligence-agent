"""Separate experimental quote-ID fixture and explicitly budgeted local commands."""

import asyncio
import json
import sys
from pathlib import Path

from career_intelligence.persistence.sqlite import get_revision
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.workflows.quote_extraction import replay_quote_extraction
from career_intelligence.workflows.quote_extraction_local import extract_quote_ids_local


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


def add_local_quote_extraction_command(commands):
    parser = commands.add_parser(
        "quote-extraction-local",
        help="Experimental local quote-ID inference; explicit flag and budget required",
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--revision", type=int)
    parser.add_argument("--ollama", action="store_true", required=True)


def run_local_quote_extraction(args, loaded) -> int:
    if loaded.settings.ollama is None:
        raise ConfigurationError("Configure the local Ollama model and loopback endpoint first")
    if loaded.settings.inference_budget is None:
        raise ConfigurationError("Configure inference_budget before local quote-ID extraction")
    revision = get_revision(loaded.settings.database_path, args.job_id, number=args.revision)
    report = asyncio.run(
        extract_quote_ids_local(
            revision,
            loaded.settings.ollama,
            loaded.settings.extraction,
            path=loaded.settings.database_path,
            policy=loaded.settings.inference_budget,
        )
    )
    print(json.dumps(report))
    if report["budget"]["state"] in {"exhausted", "unavailable", "recording_failed"}:
        print(
            json.dumps(
                {
                    "event": "inference_budget_failed",
                    "state": report["budget"]["state"],
                    "reason": report["budget"]["reason"],
                }
            ),
            file=sys.stderr,
        )
    if report["status"] != "complete":
        print(
            json.dumps(
                {
                    "event": "local_quote_extraction_failed",
                    "status": report["status"],
                    "reason": report["reason"],
                    "field": report["field"],
                }
            ),
            file=sys.stderr,
        )
        return 1
    return 0
