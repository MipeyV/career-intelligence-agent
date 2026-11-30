"""Compose offline source-reference export and validation without inference."""

import asyncio
from pathlib import Path

from career_intelligence.analysis.extraction_review import (
    extraction_review_template,
    load_extraction_review,
    validate_extraction_review,
)
from career_intelligence.persistence.sqlite import get_revision
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.workflows.extraction_replay import replay_extraction_reference


def add_extraction_review_command(commands):
    parser = commands.add_parser(
        "extraction-review", help="Prepare or validate a source-bound extraction reference"
    )
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--revision", type=int)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--template", action="store_true")
    mode.add_argument("--review", type=Path)
    parser.add_argument(
        "--response-fixture", type=Path, help="Replay a native response with --review"
    )


def run_extraction_review(args, loaded) -> dict:
    if args.template and args.response_fixture is not None:
        raise ConfigurationError("--response-fixture requires --review")
    revision = get_revision(loaded.settings.database_path, args.job_id, number=args.revision)
    if args.template:
        return extraction_review_template(revision, loaded.settings.extraction).model_dump(
            mode="json"
        )
    document = load_extraction_review(args.review)
    if args.response_fixture is not None:
        return asyncio.run(
            replay_extraction_reference(
                revision, document, args.response_fixture, limits=loaded.settings.extraction
            )
        )
    return validate_extraction_review(revision, document)
