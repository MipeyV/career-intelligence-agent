"""One read-only SQLite snapshot for bounded dashboard queries and full-scope counts."""

import unicodedata
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import LargeBinary, case, cast, func, literal, select, true
from sqlalchemy.exc import SQLAlchemyError

from career_intelligence.analysis.filtering import FILTER_VERSION, FilterDecision
from career_intelligence.persistence.sqlite import (
    StorageError,
    _check_schema,
    _engine,
    aliases,
    filter_decisions,
    jobs,
    presence,
    revisions,
    runs,
    source_runs,
)
from career_intelligence.shared.opportunities import (
    Opportunity,
    OpportunityPage,
    OpportunityQuery,
    OpportunityReason,
    SourceHealth,
)
from career_intelligence.shared.search import word_matcher, words


def _fold(value):
    return unicodedata.normalize("NFKC", value).casefold() if isinstance(value, str) else ""


def _opportunity(row, config_hash):
    if row["description_type"] not in (None, "null", "text"):
        raise StorageError("Stored description type is invalid")
    reasons = ()
    if row["decision"] != "not_current":
        review = FilterDecision.model_validate(row["filter_details"])
        if (
            review.config_hash != config_hash
            or review.filter_version != FILTER_VERSION
            or review.decision != row["decision"]
        ):
            raise StorageError("Stored filter binding is invalid")
        reasons = tuple(
            OpportunityReason(
                code=reason.code,
                field=reason.field,
                evidence=reason.evidence,
                preference=reason.preference,
            )
            for reason in review.reasons
        )
    return Opportunity(
        **{name: row[name] for name in Opportunity.model_fields if name in row},
        reasons=reasons,
    )


def _sources(connection):
    completed = func.json_extract(source_runs.c.details, "$.completed_at")
    order_time = func.coalesce(func.julianday(completed), func.julianday(runs.c.started_at))
    ranked = (
        select(
            source_runs.c.source_key,
            source_runs.c.scope_key,
            source_runs.c.status,
            completed.label("completed_at"),
            runs.c.status.label("run_status"),
            func.first_value(case((source_runs.c.status == "complete", completed)))
            .over(
                partition_by=(source_runs.c.source_key, source_runs.c.scope_key),
                order_by=(
                    case((source_runs.c.status == "complete", 0), else_=1),
                    order_time.desc(),
                    source_runs.c.id,
                ),
            )
            .label("last_complete_at"),
            func.row_number()
            .over(
                partition_by=(source_runs.c.source_key, source_runs.c.scope_key),
                order_by=(order_time.desc(), source_runs.c.id),
            )
            .label("position"),
        )
        .join(runs, runs.c.id == source_runs.c.run_id)
        .subquery()
    )
    statement = select(ranked).where(ranked.c.position == 1)
    count = connection.scalar(select(func.count()).select_from(statement.subquery()))
    rows = connection.execute(
        statement.order_by(ranked.c.source_key, ranked.c.scope_key).limit(100)
    ).mappings()
    sources = tuple(
        SourceHealth(**{key: row[key] for key in SourceHealth.model_fields}) for row in rows
    )
    return sources, count


def read_opportunities(
    path: Path, query: OpportunityQuery, config_hash: str, *, title_terms=None
) -> OpportunityPage:
    """No Store/writer, schema migration, recovery, cache, provider or collection work."""
    query = OpportunityQuery.model_validate(query.model_dump())
    if not path.is_file():
        raise StorageError("Database is unavailable; collect a fixture or verified source first")
    engine = _engine(path.resolve(), readonly=True)
    try:
        with engine.connect() as connection:
            raw = connection.connection.driver_connection
            raw.create_function("dashboard_fold", 1, _fold, deterministic=True)
            raw.create_function(
                "dashboard_words", 1, word_matcher(query.search), deterministic=True
            )
            if title_terms is not None and (
                not isinstance(title_terms, frozenset)
                or len(title_terms) > 128
                or any(not isinstance(term, str) or len(term) > 16384 for term in title_terms)
            ):
                raise StorageError("Discovery terms exceed supported bounds")

            def title_overlap(value):
                if title_terms is None or not isinstance(value, str) or len(value) > 10000:
                    return None
                return int(bool(title_terms & words(value)))

            raw.create_function("dashboard_title_words", 1, title_overlap, deterministic=True)
            # Bound expensive scans independently of result/page limits (5M VM instructions).
            remaining = 5000

            def progress():
                nonlocal remaining
                remaining -= 1
                return int(remaining <= 0)

            raw.set_progress_handler(progress, 1000)
            _check_schema(connection, allow_legacy=True)
            states = (
                select(
                    aliases.c.job_id,
                    case(
                        (func.max(case((presence.c.state == "listed", 1), else_=0)) == 1, "listed"),
                        (
                            func.min(case((presence.c.state == "removed_from_source", 1), else_=0))
                            == 1,
                            "removed_from_source",
                        ),
                        else_="uncertain",
                    ).label("availability"),
                )
                .select_from(aliases.outerjoin(presence, presence.c.alias_id == aliases.c.id))
                .group_by(aliases.c.job_id)
                .subquery()
            )

            def value(field):
                return func.json_extract(revisions.c.payload, "$." + field)

            source_html = func.json_extract(revisions.c.raw_record, "$.content")

            statement = (
                select(
                    jobs.c.id.label("job_id"),
                    jobs.c.revision,
                    value("company").label("company"),
                    value("title").label("title"),
                    value("location").label("location"),
                    jobs.c.first_seen,
                    jobs.c.last_seen,
                    func.coalesce(states.c.availability, "uncertain").label("availability"),
                    func.coalesce(filter_decisions.c.decision, "not_current").label("decision"),
                    filter_decisions.c.details.label("filter_details"),
                    (
                        (func.dashboard_title_words(value("title")) == 1)
                        if query.order == "discovery"
                        else literal(None)
                    ).label("title_word_overlap"),
                    func.substr(value("description"), 1, 100000).label("description"),
                    func.json_type(revisions.c.payload, "$.description").label("description_type"),
                    case(
                        (
                            (value("source_provider") == "greenhouse")
                            & (func.json_type(revisions.c.raw_record, "$.content") == "text")
                            & (func.length(cast(source_html, LargeBinary)) <= 300000),
                            source_html,
                        )
                    ).label("source_html"),
                    (func.coalesce(func.length(value("description")), 0) > 100000).label(
                        "description_truncated"
                    ),
                    value("official_application_url").label("application_url"),
                )
                .join(
                    revisions,
                    (jobs.c.id == revisions.c.job_id) & (jobs.c.revision == revisions.c.number),
                )
                .outerjoin(states, states.c.job_id == jobs.c.id)
                .outerjoin(
                    filter_decisions,
                    (filter_decisions.c.job_id == jobs.c.id)
                    & (filter_decisions.c.revision == jobs.c.revision)
                    & (filter_decisions.c.config_hash == config_hash),
                )
            )
            if query.search:
                haystack = (
                    func.coalesce(value("title"), "")
                    + " "
                    + func.coalesce(value("company"), "")
                    + " "
                    + func.coalesce(value("location"), "")
                )
                if query.search_mode == "words":
                    statement = statement.where(func.dashboard_words(haystack) == 1)
                else:
                    statement = statement.where(
                        func.dashboard_fold(haystack).contains(_fold(query.search), autoescape=True)
                    )
            if query.company:
                statement = statement.where(
                    func.dashboard_fold(value("company")) == _fold(query.company)
                )
            subquery = statement.subquery()
            scope = select(subquery)
            if query.availability:
                scope = scope.where(subquery.c.availability == query.availability)
            scope_rows = scope.subquery()
            scope_decisions = dict(
                connection.execute(
                    select(scope_rows.c.decision, func.count()).group_by(scope_rows.c.decision)
                ).all()
            )
            if not set(scope_decisions) <= {"keep", "review", "exclude", "not_current"}:
                raise StorageError("Stored filter state is invalid")
            reason_rows = func.json_each(scope_rows.c.filter_details, "$.reasons").table_valued(
                "value"
            )
            code = func.json_extract(reason_rows.c.value, "$.code")
            scope_reasons = dict(
                connection.execute(
                    select(code, func.count(func.distinct(scope_rows.c.job_id)))
                    .select_from(scope_rows.join(reason_rows, true()))
                    .where(code.in_(("role_uncertain", "location_uncertain", "seniority_excluded")))
                    .group_by(code)
                ).all()
            )
            company_count = connection.scalar(
                select(func.count(func.distinct(scope_rows.c.company)))
            )
            if query.decision == "profile":
                scope = scope.where(subquery.c.decision.in_(("keep", "review")))
            elif query.decision:
                scope = scope.where(subquery.c.decision == query.decision)
            filtered = scope.subquery()
            decisions = dict(
                connection.execute(
                    select(filtered.c.decision, func.count()).group_by(filtered.c.decision)
                ).all()
            )
            availability = dict(
                connection.execute(
                    select(filtered.c.availability, func.count()).group_by(filtered.c.availability)
                ).all()
            )
            if not set(decisions) <= {"keep", "review", "exclude", "not_current"}:
                raise StorageError("Stored filter state is invalid")
            ordered = select(filtered)
            if query.order == "discovery":
                reason_rows = func.json_each(filtered.c.filter_details, "$.reasons").table_valued(
                    "value"
                )
                role_match = (
                    select(1)
                    .select_from(reason_rows)
                    .where(func.json_extract(reason_rows.c.value, "$.code") == "role_match")
                    .correlate(filtered)
                    .exists()
                )
                ordered = ordered.order_by(
                    case((filtered.c.decision == "keep", 0), else_=1),
                    role_match.desc(),
                    filtered.c.title_word_overlap.desc(),
                    func.json_extract(filtered.c.filter_details, "$.location_rank")
                    .is_not(None)
                    .desc(),
                )
            ordered = ordered.order_by(filtered.c.first_seen.desc(), filtered.c.job_id)
            rows = connection.execute(
                ordered.limit(query.page_size).offset((query.page - 1) * query.page_size)
            ).mappings()
            items = tuple(_opportunity(row, config_hash) for row in rows)
            selected = None
            if query.selected_id:
                row = (
                    connection.execute(
                        select(filtered).where(filtered.c.job_id == query.selected_id).limit(1)
                    )
                    .mappings()
                    .first()
                )
                if row:
                    selected = _opportunity(row, config_hash)
            sources, source_count = _sources(connection)
            return OpportunityPage(
                total=sum(decisions.values()),
                page=query.page,
                page_size=query.page_size,
                decisions=decisions,
                scope_decisions=scope_decisions,
                scope_reasons=scope_reasons,
                company_count=company_count,
                availability=availability,
                items=items,
                selected=selected,
                sources=sources,
                source_count=source_count,
            )
    except (SQLAlchemyError, ValidationError, ValueError, TypeError):
        raise StorageError("Stored opportunities could not be read safely") from None
    finally:
        engine.dispose()
