"""Compose offline source-reference export and validation without inference."""

from pathlib import Path

from career_intelligence.analysis.extraction_review import (
    extraction_review_template,
    load_extraction_review,
    validate_extraction_review,
)
from career_intelligence.persistence.sqlite import get_revision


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


def run_extraction_review(args, loaded) -> dict:
    revision = get_revision(loaded.settings.database_path, args.job_id, number=args.revision)
    if args.template:
        return extraction_review_template(revision, loaded.settings.extraction).model_dump(
            mode="json"
        )
    return validate_extraction_review(revision, load_extraction_review(args.review))
