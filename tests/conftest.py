"""Offline tests: any attempt to open a network connection fails immediately."""

import socket
from pathlib import Path

import pytest
import yaml


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    original_socketpair = socket.socketpair
    original_connect = socket.socket.connect

    def forbidden(*args, **kwargs):
        raise AssertionError("Network access is forbidden in offline tests")

    def local_socketpair(*args, **kwargs):
        # Windows implements the event loop's internal socketpair over loopback.
        with monkeypatch.context() as local:
            local.setattr(socket.socket, "connect", original_connect)
            return original_socketpair(*args, **kwargs)

    monkeypatch.setattr(socket, "socketpair", local_socketpair)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)


@pytest.fixture
def config_files(tmp_path):
    directory = tmp_path / "configuration"
    directory.mkdir()
    profile = {
        "schema_version": 1,
        "preferences": {
            "availability": "2028-10",
            "target_roles": ["Machine Learning Engineer"],
            "compensation": {"currency": "EUR", "target_annual_total": 100000},
        },
    }
    companies = {
        "schema_version": 1,
        "companies": [
            {
                "key": "example-company",
                "name": "Example Company",
                "category": "big-tech-ai",
                "disabled_reason": "Not yet verified",
            }
        ],
    }
    settings = {
        "schema_version": 1,
        "profile_file": "profile.yml",
        "companies_file": "companies.yml",
        "database_path": "../state/jobs.sqlite3",
    }
    documents = {"settings": settings, "profile": profile, "companies": companies}

    def write(name, data):
        path = directory / f"{name}.yml"
        path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")
        return path

    for name, data in documents.items():
        write(name, data)
    return directory / "settings.yml", documents, write


@pytest.fixture
def repository_root():
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def dashboard_workspace(config_files):
    """Only synthetic public postings; never an existing user database."""
    from datetime import UTC, datetime

    from career_intelligence.collection.models import CollectionPreview, CollectionSnapshot, Posting
    from career_intelligence.config import load_configuration
    from career_intelligence.persistence.sqlite import Store

    settings, _, _ = config_files
    loaded = load_configuration(settings)
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    posts = [
        Posting(
            source_provider="greenhouse",
            source_scope="synthetic",
            source_post_id=str(index),
            company_key="example-company",
            company="Example Company",
            title="Ingénieur ÉTUDES %_" if index == 0 else f"Research Engineer {index:02}",
            description="Build models & tools. <script>alert('untrusted')</script>",
            location=None if index == 0 else "Paris",
            observed_at=moment,
            source_url=f"https://example.invalid/jobs/{index}",
            official_application_url=f"https://example.invalid/apply?gh_jid={index}",
            raw_record={"private": "PRIVATE_RAW"},
        )
        for index in range(35)
    ]
    snapshot = CollectionSnapshot(
        source_key="example-company:careers",
        scope_key="greenhouse:synthetic",
        started_at=moment,
        completed_at=moment,
        status="complete",
        expected_total=35,
        observed_total=35,
        records=posts,
    )
    with Store(loaded.settings.database_path) as store:
        store.ingest(CollectionPreview(mode="fixture", snapshots=[snapshot]))
    return settings, loaded, snapshot
