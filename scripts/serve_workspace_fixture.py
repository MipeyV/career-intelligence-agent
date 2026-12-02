"""Disposable synthetic browser-test server. Never loads an operator's configuration."""

import argparse
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from career_intelligence.api.app import create_app
from career_intelligence.collection.models import CollectionPreview, CollectionSnapshot, Posting
from career_intelligence.config import load_configuration
from career_intelligence.persistence.sqlite import Store
from career_intelligence.shared.html import description_text

TOKEN = "synthetic-browser-tests-only-000000000000000"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8876)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    temporary_root = root / ".pytest_cache"
    temporary_root.mkdir(exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="workspace-web-", dir=temporary_root)).resolve()
    assert directory.is_relative_to(temporary_root.resolve())
    profile = {
        "schema_version": 1,
        "preferences": {
            "target_roles": ["Machine Learning Engineer", "Research Engineer"],
            "locations": ["Paris"],
            "compensation": {"currency": "EUR", "target_annual_total": 100000},
        },
    }
    companies = {
        "schema_version": 1,
        "companies": [
            {
                "key": "synthetic-studio",
                "name": "Atelier démo",
                "category": "big-tech-ai",
                "sources": [
                    {
                        "key": "synthetic-careers",
                        "provider": "greenhouse",
                        "board_token": "synthetic",
                        "official_careers_url": "https://example.invalid/careers",
                        "enabled": True,
                    }
                ],
            }
        ],
    }
    settings = {
        "schema_version": 1,
        "profile_file": "profile.local.yml",
        "companies_file": "companies.yml",
        "database_path": "jobs.sqlite3",
        "filters": {"excluded_title_seniority": ["Senior"]},
    }
    for name, value in [
        ("profile.local", profile),
        ("companies", companies),
        ("settings.local", settings),
    ]:
        (directory / f"{name}.yml").write_text(json.dumps(value), encoding="utf-8")
    loaded = load_configuration(directory / "settings.local.yml")
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    markup = (
        "<h2>Votre mission</h2><p>Construire des outils de recherche.</p>"
        "<ul><li>Développer avec <strong>Python</strong>.</li>"
        "<li>Tester et documenter les résultats.</li></ul>"
    )
    posts = [
        Posting(
            source_provider="greenhouse",
            source_scope="synthetic",
            source_post_id=str(index),
            company_key="synthetic-studio",
            company="Atelier démo",
            title=(
                "Senior Research Engineer"
                if index == 2
                else "Untrusted <img src=x onerror=alert(1)>"
                if index == 3
                else f"Machine Learning Engineer · {index:02}"
            ),
            description=description_text(markup),
            location="Paris" if index % 2 == 0 else None,
            observed_at=moment,
            source_url=f"https://example.invalid/jobs/{index}",
            official_application_url=f"https://example.invalid/apply?gh_jid={index}",
            raw_record={"content": markup, "private": "PRIVATE_RAW"},
        )
        for index in range(35)
    ]
    snapshot = CollectionSnapshot(
        source_key="synthetic-careers",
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
        store.refilter(loaded.profile, loaded.settings.filters)
    # This database is synthetic and retained in an ignored directory; no existing files are reset.
    import uvicorn

    app = create_app(
        lambda: load_configuration(directory / "settings.local.yml"),
        session_token=TOKEN,
        port=args.port,
        assets=root / "web/dist",
        profile_config=directory / "settings.local.yml",
        edit_profile=True,
    )
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=args.port,
        access_log=False,
        proxy_headers=False,
        ws="none",
        log_level="warning",
    )


if __name__ == "__main__":
    main()
