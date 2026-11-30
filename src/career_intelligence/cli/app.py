"""Validate settings or preview collection without persisting state."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from career_intelligence import __version__
from career_intelligence.analysis.compensation.comparison import (
    compare_compensation,
    load_comparison_policy,
)
from career_intelligence.analysis.compensation.packages import (
    load_package_review,
    package_template,
    reconcile_packages,
)
from career_intelligence.analysis.compensation.service import (
    assess_compensation,
    compensation_template,
    load_compensation_review,
)
from career_intelligence.analysis.eligibility import (
    assess_eligibility,
    load_review,
    review_template,
)
from career_intelligence.analysis.extraction import extract_revision
from career_intelligence.analysis.filtering import configuration_hash
from career_intelligence.analysis.matching.proposals import (
    propose_matching_local,
    replay_matching_proposal,
)
from career_intelligence.analysis.matching.ranking import MAX_RANKING_REVIEWS, rank_matching
from career_intelligence.analysis.matching.service import (
    assess_matching,
    load_matching_review,
    load_policy,
    matching_template,
)
from career_intelligence.cli.cache import add_cache_commands, run_cache_command
from career_intelligence.cli.extraction_review import (
    add_extraction_review_command,
    run_extraction_review,
)
from career_intelligence.cli.presentation import change_table, job_table
from career_intelligence.cli.quote_extraction import (
    add_local_quote_extraction_command,
    add_quote_extraction_command,
    run_local_quote_extraction,
    run_quote_extraction,
)
from career_intelligence.collection.service import preview
from career_intelligence.config import load_configuration
from career_intelligence.persistence.backup import copy_database
from career_intelligence.persistence.inference_budget import read_budget
from career_intelligence.persistence.sqlite import (
    StorageError,
    Store,
    get_latest_revisions,
    get_revision,
    list_changes,
    list_jobs,
)
from career_intelligence.providers.budgeted import BudgetedProvider
from career_intelligence.providers.fixture import FixtureProvider
from career_intelligence.providers.ollama import OllamaProvider
from career_intelligence.shared.dates import exact_date
from career_intelligence.shared.validation import ConfigurationError
from career_intelligence.workflows.budgets import PersistentBudgetGate
from career_intelligence.workflows.extraction import extract_with_cache
from career_intelligence.workflows.matching_cache import matching_with_cache


def _print_inference(result, budget):
    if budget is None:
        print(json.dumps(result.model_dump(mode="json")))
        return
    print(
        json.dumps(
            {
                "schema_version": 2,
                "budget": budget.report.model_dump(mode="json"),
                "result": result.model_dump(mode="json"),
            }
        )
    )
    if budget.report.state in {"exhausted", "unavailable", "recording_failed"}:
        print(
            json.dumps(
                {
                    "event": "inference_budget_failed",
                    "state": budget.report.state,
                    "reason": budget.report.reason,
                }
            ),
            file=sys.stderr,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="career-intelligence", description="Validate configuration and preview job collection."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    add_cache_commands(commands)
    budget_parser = commands.add_parser("budget", help="Inspect configured inference reservations")
    budget_commands = budget_parser.add_subparsers(dest="budget_command", required=True)
    budget_show = budget_commands.add_parser("show", help="Read budget caps and reserved usage")
    budget_show.add_argument("--config", type=Path, required=True)
    config_parser = commands.add_parser("config", help="Inspect configuration")
    config_commands = config_parser.add_subparsers(dest="config_command", required=True)
    validate_parser = config_commands.add_parser(
        "validate", help="Validate settings and linked YAML"
    )
    validate_parser.add_argument("--config", type=Path, required=True, help="Path to settings YAML")
    collect_parser = commands.add_parser("collect", help="Preview normalized jobs as JSON")
    collect_parser.add_argument("--config", type=Path, required=True, help="Path to settings YAML")
    mode = collect_parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fixture", type=Path, help="Read a Greenhouse JSON response offline")
    mode.add_argument(
        "--live", action="store_true", help="Fetch enabled Greenhouse boards over HTTPS"
    )
    collect_parser.add_argument("--source", help="Select one enabled source for live collection")
    collect_parser.add_argument(
        "--persist", action="store_true", help="Save observations to SQLite"
    )
    jobs_parser = commands.add_parser("jobs", help="Inspect persisted opportunities")
    jobs_commands = jobs_parser.add_subparsers(dest="jobs_command", required=True)
    add_extraction_review_command(jobs_commands)
    add_quote_extraction_command(jobs_commands)
    add_local_quote_extraction_command(jobs_commands)
    jobs_list = jobs_commands.add_parser("list", help="List current job revisions as JSON")
    jobs_list.add_argument("--config", type=Path, required=True)
    jobs_list.add_argument("--limit", type=int, default=100)
    jobs_list.add_argument("--offset", type=int, default=0)
    jobs_list.add_argument("--format", choices=["json", "table"], default="json")
    jobs_list.add_argument("--decision", help="Comma-separated keep,review,exclude labels")
    refilter_parser = jobs_commands.add_parser(
        "refilter", help="Evaluate stored jobs with current preferences"
    )
    refilter_parser.add_argument("--config", type=Path, required=True)
    extraction_parser = jobs_commands.add_parser(
        "extract", help="Extract quoted facts from a stored revision (fixture or local Ollama)"
    )
    extraction_parser.add_argument("--config", type=Path, required=True)
    extraction_parser.add_argument("--job-id", required=True)
    extraction_parser.add_argument("--revision", type=int)
    extraction_mode = extraction_parser.add_mutually_exclusive_group(required=True)
    extraction_mode.add_argument("--response-fixture", type=Path)
    extraction_mode.add_argument(
        "--ollama", action="store_true", help="Call configured local Ollama"
    )
    extraction_parser.add_argument(
        "--cache", action="store_true", help="Cache grounded extractions locally"
    )
    extraction_parser.add_argument(
        "--refresh-cache", action="store_true", help="Replace cache after a successful attempt"
    )
    extraction_parser.add_argument(
        "--model-revision", help="Declared SHA-256 model digest for cached Ollama"
    )
    eligibility_parser = jobs_commands.add_parser(
        "eligibility", help="Assess locally reviewed requirements without changing job state"
    )
    eligibility_parser.add_argument("--config", type=Path, required=True)
    eligibility_parser.add_argument("--job-id", required=True)
    eligibility_parser.add_argument("--revision", type=int)
    eligibility_mode = eligibility_parser.add_mutually_exclusive_group(required=True)
    eligibility_mode.add_argument("--template", action="store_true")
    eligibility_mode.add_argument("--requirements", type=Path)
    eligibility_parser.add_argument("--as-of", help="Exact YYYY-MM-DD assessment date")
    matching_parser = jobs_commands.add_parser(
        "match", help="Aggregate locally reviewed dimension ratings without changing job state"
    )
    matching_parser.add_argument("--config", type=Path, required=True)
    matching_parser.add_argument("--job-id", required=True)
    matching_parser.add_argument("--revision", type=int)
    matching_parser.add_argument("--policy", type=Path, required=True)
    matching_mode = matching_parser.add_mutually_exclusive_group(required=True)
    matching_mode.add_argument("--template", action="store_true")
    matching_mode.add_argument("--review", type=Path)
    matching_mode.add_argument(
        "--response-fixture",
        type=Path,
        help="Replay a local proposal response; review stays required",
    )
    matching_mode.add_argument(
        "--ollama",
        action="store_true",
        help="Propose dimensions with configured local profile sharing",
    )
    matching_parser.add_argument(
        "--cache", action="store_true", help="Store private unreviewed proposals locally"
    )
    matching_parser.add_argument("--refresh-cache", action="store_true")
    matching_parser.add_argument(
        "--model-revision", help="Declared SHA-256 digest for cached Ollama"
    )
    ranking_parser = jobs_commands.add_parser(
        "rank", help="Compare selected current reviews on the same assessed dimensions"
    )
    ranking_parser.add_argument("--config", type=Path, required=True)
    ranking_parser.add_argument("--policy", type=Path, required=True)
    ranking_parser.add_argument("--review", type=Path, action="append", required=True)
    pay_parser = jobs_commands.add_parser(
        "compensation", help="Normalize reviewed compensation with separate provenance"
    )
    pay_parser.add_argument("--config", type=Path, required=True)
    pay_parser.add_argument("--job-id", required=True)
    pay_parser.add_argument("--revision", type=int)
    pay_mode = pay_parser.add_mutually_exclusive_group(required=True)
    pay_mode.add_argument("--template", action="store_true")
    pay_mode.add_argument("--review", type=Path)
    pay_details = pay_parser.add_mutually_exclusive_group()
    pay_details.add_argument(
        "--compare-policy", type=Path, help="Compare explicit employer totals with profile goals"
    )
    pay_details.add_argument(
        "--packages-template", action="store_true", help="Prepare an unreviewed package template"
    )
    pay_details.add_argument(
        "--packages-review", type=Path, help="Check reviewed employer packages and alternatives"
    )
    changes_parser = commands.add_parser("changes", help="Inspect durable change events")
    changes_commands = changes_parser.add_subparsers(dest="changes_command", required=True)
    changes_list = changes_commands.add_parser("list", help="List change events as JSON")
    changes_list.add_argument("--config", type=Path, required=True)
    changes_list.add_argument("--since-run", help="Exclude this run and earlier runs")
    changes_list.add_argument("--limit", type=int, default=100)
    changes_list.add_argument("--offset", type=int, default=0)
    changes_list.add_argument("--format", choices=["json", "table"], default="json")
    database_parser = commands.add_parser("db", help="Back up or restore a SQLite database")
    database_commands = database_parser.add_subparsers(dest="db_command", required=True)
    backup_parser = database_commands.add_parser(
        "backup", help="Create a consistent database snapshot"
    )
    backup_parser.add_argument("--config", type=Path, required=True)
    backup_parser.add_argument("--output", type=Path, required=True)
    restore_parser = database_commands.add_parser(
        "restore", help="Restore into a new database file"
    )
    restore_parser.add_argument("--backup", type=Path, required=True)
    restore_parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "jobs" and args.jobs_command == "match":
        if (args.cache or args.refresh_cache or args.model_revision is not None) and (
            args.template or args.review is not None
        ):
            matching_parser.error("cache options require --response-fixture or --ollama")
        if args.refresh_cache and not args.cache:
            matching_parser.error("--refresh-cache requires --cache")
        if args.model_revision is not None and not (args.cache and args.ollama):
            matching_parser.error("--model-revision requires --cache and --ollama")
    if args.command == "jobs" and args.jobs_command == "extract":
        if args.refresh_cache and not args.cache:
            extraction_parser.error("--refresh-cache requires --cache")
        if args.model_revision is not None and not (args.cache and args.ollama):
            extraction_parser.error("--model-revision requires --cache and --ollama")
    if (
        args.command == "jobs"
        and args.jobs_command == "compensation"
        and (args.compare_policy is not None or args.packages_template or args.packages_review)
        and args.template
    ):
        pay_parser.error("each comparison/package option requires --review")
    if (
        args.command == "jobs"
        and args.jobs_command == "rank"
        and len(args.review) > MAX_RANKING_REVIEWS
    ):
        ranking_parser.error("--review accepts at most 64 documents")
    assessment_date = None
    if args.command == "jobs" and args.jobs_command == "eligibility" and not args.template:
        try:
            assessment_date = exact_date(args.as_of or "")
        except ValueError:
            eligibility_parser.error("--as-of requires an exact YYYY-MM-DD date")
    if args.command == "collect" and args.source is not None and not args.live:
        collect_parser.error("--source requires --live")
    selected_decisions = None
    if args.command == "jobs" and args.jobs_command == "list" and args.decision is not None:
        selected_decisions = {label.strip() for label in args.decision.split(",")}
        if not selected_decisions <= {"keep", "review", "exclude"}:
            jobs_list.error("--decision accepts keep,review,exclude")
    try:
        if args.command == "db" and args.db_command == "restore":
            restored = copy_database(args.backup, args.destination)
            print(json.dumps({"event": "database_restored", **restored}))
            return 0
        loaded = load_configuration(args.config)
        if args.command == "jobs" and args.jobs_command == "quote-extraction-local":
            return run_local_quote_extraction(args, loaded)
        if args.command == "jobs" and args.jobs_command == "quote-extraction":
            result = run_quote_extraction(args, loaded)
            print(json.dumps(result))
            if result["status"] not in {"catalog", "complete"}:
                print(
                    json.dumps(
                        {
                            "event": "quote_extraction_failed",
                            "status": result["status"],
                            "reason": result["reason"],
                            "field": result["field"],
                        }
                    ),
                    file=sys.stderr,
                )
                return 1
            return 0
        if args.command == "jobs" and args.jobs_command == "extraction-review":
            result = run_extraction_review(args, loaded)
            print(json.dumps(result))
            if args.response_fixture is not None and result["validation"]["status"] != "complete":
                print(
                    json.dumps(
                        {
                            "event": "extraction_replay_failed",
                            "status": result["validation"]["status"],
                        }
                    ),
                    file=sys.stderr,
                )
                return 1
            return 0
        if args.command == "cache":
            print(
                json.dumps(
                    run_cache_command(args, loaded.settings.database_path).model_dump(mode="json")
                )
            )
            return 0
        if args.command == "budget":
            if loaded.settings.inference_budget is None:
                raise ConfigurationError(
                    "Configure inference_budget before inspecting reservations"
                )
            usage = read_budget(loaded.settings.database_path, loaded.settings.inference_budget)
            print(
                json.dumps(
                    {
                        "schema_version": 2,
                        "usage": usage.model_dump(mode="json"),
                        "actual_input_tokens": usage.provider_reported_input_tokens,
                        "actual_output_tokens": usage.provider_reported_output_tokens,
                        "actual_cost": None,
                    }
                )
            )
            return 0
        if args.command == "jobs" and args.jobs_command == "compensation":
            revision = get_revision(
                loaded.settings.database_path, args.job_id, number=args.revision
            )
            if args.template:
                result = compensation_template(revision)
            else:
                review = load_compensation_review(args.review)
                if args.packages_template:
                    result = package_template(revision, review)
                elif args.packages_review is not None:
                    result = reconcile_packages(
                        revision, review, load_package_review(args.packages_review)
                    )
                elif args.compare_policy is not None:
                    result = compare_compensation(
                        revision,
                        review,
                        loaded.profile,
                        load_comparison_policy(args.compare_policy),
                    )
                else:
                    result = assess_compensation(revision, review)
            print(json.dumps(result))
            return 0
        if args.command == "jobs" and args.jobs_command == "rank":
            policy = load_policy(args.policy)
            reviews = []
            for path in args.review:
                try:
                    reviews.append(load_matching_review(path))
                except ConfigurationError:
                    reviews.append(None)
            selected = get_latest_revisions(
                loaded.settings.database_path,
                {review.job_id for review in reviews if review is not None},
            )
            result = rank_matching(selected, loaded.profile, policy, reviews)
            print(json.dumps(result))
            if result["issues"]:
                print(
                    json.dumps(
                        {"event": "ranking_inputs_rejected", "count": len(result["issues"])}
                    ),
                    file=sys.stderr,
                )
            return {"complete": 0, "partial": 3, "failed": 1}[result["status"]]
        if args.command == "jobs" and args.jobs_command == "match":
            if args.ollama and loaded.settings.ollama is None:
                raise ConfigurationError("Configure the ollama model and loopback endpoint first")
            policy = load_policy(args.policy)
            revision = get_revision(
                loaded.settings.database_path, args.job_id, number=args.revision
            )
            if args.response_fixture is not None or args.ollama:
                budget = (
                    PersistentBudgetGate(
                        loaded.settings.database_path, loaded.settings.inference_budget, "matching"
                    )
                    if args.ollama and loaded.settings.inference_budget is not None
                    else None
                )
                proposal = (
                    None
                    if args.cache
                    else asyncio.run(
                        propose_matching_local(
                            revision,
                            loaded.profile,
                            policy,
                            settings=loaded.settings.ollama,
                            sharing=loaded.settings.matching_local,
                            limits=loaded.settings.matching_proposals,
                            budget=budget,
                        )
                        if args.ollama
                        else replay_matching_proposal(
                            revision,
                            loaded.profile,
                            policy,
                            args.response_fixture,
                            limits=loaded.settings.matching_proposals,
                        )
                    )
                )
                if args.cache:
                    envelope = asyncio.run(
                        matching_with_cache(
                            loaded.settings.database_path,
                            revision,
                            loaded.profile,
                            policy,
                            limits=loaded.settings.matching_proposals,
                            fixture=args.response_fixture,
                            settings=loaded.settings.ollama if args.ollama else None,
                            sharing=loaded.settings.matching_local if args.ollama else None,
                            model_revision=args.model_revision,
                            refresh=args.refresh_cache,
                            budget=budget,
                        )
                    )
                    proposal = envelope.result
                    _print_inference(envelope, budget)
                    if envelope.cache_status in {"rejected", "unavailable", "write_failed"}:
                        print(
                            json.dumps(
                                {"event": "matching_cache_failed", "status": envelope.cache_status}
                            ),
                            file=sys.stderr,
                        )
                else:
                    _print_inference(proposal, budget)
                if proposal.status != "complete":
                    print(
                        json.dumps(
                            {"event": "matching_proposal_failed", "status": proposal.status}
                        ),
                        file=sys.stderr,
                    )
                return 0 if proposal.status == "complete" else 1
            result = (
                matching_template(revision, loaded.profile, policy)
                if args.template
                else assess_matching(
                    revision, loaded.profile, policy, load_matching_review(args.review)
                )
            )
            print(json.dumps(result))
            return 0
        if args.command == "jobs" and args.jobs_command == "eligibility":
            revision = get_revision(
                loaded.settings.database_path, args.job_id, number=args.revision
            )
            result = (
                review_template(revision, loaded.profile)
                if args.template
                else assess_eligibility(
                    revision, loaded.profile, load_review(args.requirements), as_of=assessment_date
                )
            )
            print(json.dumps(result))
            return 0
        if args.command == "jobs" and args.jobs_command == "extract":
            if args.ollama and loaded.settings.ollama is None:
                raise ConfigurationError("Configure the ollama model and loopback endpoint first")
            revision = get_revision(
                loaded.settings.database_path, args.job_id, number=args.revision
            )
            limits = loaded.settings.extraction
            provider = (
                OllamaProvider(loaded.settings.ollama, limits)
                if args.ollama
                else FixtureProvider(args.response_fixture, limits.max_output_bytes)
            )
            budget = (
                PersistentBudgetGate(
                    loaded.settings.database_path, loaded.settings.inference_budget, "extraction"
                )
                if args.ollama and loaded.settings.inference_budget is not None
                else None
            )
            if args.cache:
                envelope = asyncio.run(
                    extract_with_cache(
                        loaded.settings.database_path,
                        revision,
                        provider,
                        limits=limits,
                        model_revision=args.model_revision,
                        refresh=args.refresh_cache,
                        budget=budget,
                    )
                )
                result = envelope.result
                _print_inference(envelope, budget)
                if envelope.cache_status in {"rejected", "unavailable", "write_failed"}:
                    print(
                        json.dumps(
                            {"event": "extraction_cache_failed", "status": envelope.cache_status}
                        ),
                        file=sys.stderr,
                    )
            else:
                result = asyncio.run(
                    extract_revision(
                        revision,
                        BudgetedProvider(provider, budget) if budget else provider,
                        provider_name="ollama" if args.ollama else "fixture",
                        limits=limits,
                        model_name=loaded.settings.ollama.model if args.ollama else None,
                    )
                )
                _print_inference(result, budget)
            if result.status != "complete":
                print(
                    json.dumps(
                        {
                            "event": "extraction_failed",
                            "status": result.status,
                            **(
                                {
                                    "reason": result.diagnostic.reason,
                                    "field": result.diagnostic.field,
                                }
                                if result.diagnostic is not None
                                else {}
                            ),
                        }
                    ),
                    file=sys.stderr,
                )
            return 0 if result.status == "complete" else 1
        if args.command == "db":
            backup = copy_database(loaded.settings.database_path, args.output)
            print(json.dumps({"event": "database_backed_up", **backup}))
            return 0
        if args.command == "changes":
            records = list_changes(
                loaded.settings.database_path,
                since_run=args.since_run,
                limit=args.limit,
                offset=args.offset,
            )
            print(
                change_table(records)
                if args.format == "table"
                else json.dumps({"schema_version": 1, "changes": records})
            )
            return 0
        if args.command == "jobs":
            if args.jobs_command == "refilter":
                if not loaded.settings.database_path.is_file():
                    raise StorageError("Database does not exist. Run collect with --persist first")
                with Store(loaded.settings.database_path) as store:
                    summary = store.refilter(loaded.profile, loaded.settings.filters)
                print(json.dumps({"schema_version": 1, "event": "jobs_refiltered", **summary}))
                return 0
            records = list_jobs(
                loaded.settings.database_path,
                limit=args.limit,
                offset=args.offset,
                config_hash=configuration_hash(loaded.profile, loaded.settings.filters),
                decisions=selected_decisions,
            )
            print(
                job_table(records)
                if args.format == "table"
                else json.dumps({"schema_version": 1, "jobs": records})
            )
            return 0
        if args.command == "collect":
            if args.persist:
                with Store(loaded.settings.database_path) as store:
                    result = asyncio.run(
                        preview(
                            loaded,
                            fixture=args.fixture,
                            source_key=args.source,
                        )
                    )
                    saved = store.ingest(result, loaded.settings.reconciliation)
                    filters = store.refilter(loaded.profile, loaded.settings.filters)
                    saved["filters"] = filters
                print(json.dumps({"event": "collection_persisted", **saved}), file=sys.stderr)
                if saved["status"] == "failed":
                    return 1
            else:
                result = asyncio.run(preview(loaded, fixture=args.fixture, source_key=args.source))
            for snapshot in result.snapshots:
                if snapshot.issues:
                    print(
                        json.dumps(
                            {
                                "event": "collection_source_issues",
                                "source_key": snapshot.source_key,
                                "status": snapshot.status,
                                "issues": [issue.model_dump() for issue in snapshot.issues],
                            }
                        ),
                        file=sys.stderr,
                    )
            print(json.dumps(result.model_dump(mode="json")))
            return result.exit_code
    except ConfigurationError as exc:
        print(json.dumps({"event": "configuration_error", "message": str(exc)}), file=sys.stderr)
        return 2
    except (StorageError, SQLAlchemyError, OSError) as exc:
        message = str(exc) if isinstance(exc, StorageError) else "Database operation failed"
        print(json.dumps({"event": "storage_error", "message": message}), file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "event": "configuration_valid",
                "schema_version": loaded.settings.schema_version,
                "company_count": len(loaded.watchlist.companies),
                "enabled_source_count": sum(
                    source.enabled
                    for company in loaded.watchlist.companies
                    for source in company.sources
                ),
            }
        )
    )
    return 0
