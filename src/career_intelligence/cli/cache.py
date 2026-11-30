"""CLI composition for explicit derived-cache retention."""

from pathlib import Path

from career_intelligence.persistence.cache_retention import (
    prune_extractions,
    prune_matching_proposals,
)
from career_intelligence.shared.cache_retention import CachePruneRequest
from career_intelligence.shared.validation import ConfigurationError


def add_cache_commands(commands):
    parser = commands.add_parser("cache", help="Manage separately selected derived responses")
    actions = parser.add_subparsers(dest="cache_command", required=True)
    for command, help_text in (
        ("prune", "Preview one batch of old extraction cache entries"),
        ("prune-matching", "Preview one batch of potentially private matching proposals"),
    ):
        prune = actions.add_parser(command, help=help_text)
        _add_retention_arguments(prune)


def _add_retention_arguments(prune):
    prune.add_argument("--config", type=Path, required=True)
    prune.add_argument("--before", required=True, help="Exclusive timestamp cutoff with timezone")
    prune.add_argument("--batch-size", type=int, default=100, help="Inspect 1 to 1000 entries")
    prune.add_argument("--after-key", help="Resume after a previous batch cursor")
    prune.add_argument("--apply", action="store_true", help="Delete eligible entries in this batch")


def run_cache_command(args, path):
    try:
        request = CachePruneRequest(
            before=args.before,
            batch_size=args.batch_size,
            after_key=args.after_key,
            apply=args.apply,
        )
    except ValueError:
        raise ConfigurationError("Invalid cache retention arguments") from None
    if args.cache_command == "prune-matching":
        return prune_matching_proposals(path, request)
    if args.cache_command == "prune":
        return prune_extractions(path, request)
    raise ConfigurationError("Unknown cache retention command")
