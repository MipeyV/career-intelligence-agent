"""Install the built wheel with locked runtime requirements, then validate it outside the repo."""

import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path


def run(*args: str, cwd: Path | None = None, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        args, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=120
    )
    if result.returncode:
        raise RuntimeError(f"Command failed: {args[0]}\n{result.stdout}\n{result.stderr}")
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extra", choices=["ollama", "dashboard", "api"])
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    wheels = list((root / "dist").glob("*.whl"))
    if len(wheels) != 1:
        raise RuntimeError(
            "Expected one built wheel in dist; remove obsolete build artifacts first"
        )
    env = dict(os.environ, PYTHONUTF8="1")
    env.pop("PYTHONPATH", None)
    with tempfile.TemporaryDirectory(prefix="career-wheel-") as temporary:
        directory = Path(temporary)
        venv = directory / "environment"
        run("uv", "venv", "--python", "3.12", str(venv), cwd=root, env=env)
        python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        # Install directly from the lock. A prior uv sync caches locked artifacts,
        # but need not cache registry metadata for a second pip-style resolution.
        install_env = dict(env, UV_PROJECT_ENVIRONMENT=str(venv))
        run(
            "uv",
            "sync",
            "--locked",
            "--no-dev",
            "--no-install-project",
            "--offline",
            *(["--extra", args.extra] if args.extra else []),
            cwd=root,
            env=install_env,
        )
        run(
            "uv",
            "pip",
            "install",
            "--offline",
            "--no-deps",
            "--python",
            str(python),
            str(wheels[0]),
            cwd=root,
            env=env,
        )
        run(str(python), "-m", "career_intelligence", "--help", cwd=directory, env=env)
        # Invoke the installed console entry point through Python so the smoke check
        # also works on Windows hosts that restrict generated .exe launchers in Temp.
        entry_point_script = (
            "import sys; from importlib.metadata import distribution; "
            "entry = next(ep for ep in distribution('career-intelligence').entry_points "
            "if ep.group == 'console_scripts' and ep.name == 'career-intelligence'); "
            "sys.exit(entry.load()())"
        )
        output = run(
            str(python),
            "-c",
            entry_point_script,
            "config",
            "validate",
            "--config",
            str(root / "conf/settings.yml"),
            cwd=directory,
            env=env,
        )
        assert json.loads(output)["event"] == "configuration_valid"
        unicode_fixture = json.loads(
            (root / "tests/fixtures/greenhouse/initial.json").read_text(encoding="utf-8")
        )
        unicode_title = "Synthetic \u2265 research \u6771\u4eac \U0001f9ea"
        unicode_fixture["jobs"][0]["title"] = unicode_title
        unicode_path = directory / "unicode-fixture.json"
        unicode_path.write_text(json.dumps(unicode_fixture, ensure_ascii=False), encoding="utf-8")
        unicode_output = run(
            str(python),
            "-c",
            entry_point_script,
            "collect",
            "--config",
            str(root / "conf/settings.yml"),
            "--fixture",
            str(unicode_path),
            cwd=directory,
            env=dict(env, PYTHONUTF8="0", PYTHONIOENCODING="cp1252:strict"),
        )
        assert unicode_output.isascii()
        assert json.loads(unicode_output)["snapshots"][0]["records"][0]["title"] == unicode_title
        extraction_help = run(
            str(python),
            "-c",
            entry_point_script,
            "jobs",
            "extract",
            "--help",
            cwd=directory,
            env=env,
        )
        assert "--response-fixture" in extraction_help
        assert "--ollama" in extraction_help
        assert "--cache" in extraction_help and "--refresh-cache" in extraction_help
        cache_smoke = (
            "import asyncio, json; from pathlib import Path; "
            "from career_intelligence.config import load_configuration; "
            "from career_intelligence.collection.service import preview; "
            "from career_intelligence.persistence.sqlite import Store, list_jobs, get_revision; "
            "from career_intelligence.providers.fixture import FixtureProvider; "
            "from career_intelligence.workflows.extraction import extract_with_cache; "
            f"config = load_configuration(Path({str(root / 'conf/settings.yml')!r})); "
            "snapshot = asyncio.run(preview(config, fixture=Path("
            f"{str(root / 'tests/fixtures/greenhouse/initial.json')!r}))); "
            "path = Path('cache-smoke.sqlite3'); "
            "\nwith Store(path) as store:\n    store.ingest(snapshot)\n"
            "job = next(job for job in list_jobs(path) "
            "if job['payload']['title'] == 'Research Engineer'); "
            "revision = get_revision(path, job['id']); provider = FixtureProvider(Path("
            f"{str(root / 'tests/fixtures/extraction/initial-response.json')!r}), 131072); "
            "first = asyncio.run(extract_with_cache(path, revision, provider, "
            "limits=config.settings.extraction)); "
            "second = asyncio.run(extract_with_cache(path, revision, provider, "
            "limits=config.settings.extraction)); "
            "assert first.cache_status == 'stored' and second.cache_status == 'hit'; "
            "assert second.result.provider_attempts == 0; "
            "assert second.result.extraction == first.result.extraction; "
            "from career_intelligence.analysis.extraction_review import "
            "extraction_review_template, load_extraction_review, validate_extraction_review; "
            "reference = extraction_review_template(revision, config.settings.extraction); "
            "reference_path = Path('extraction-reference.json'); "
            "reference_path.write_text(reference.model_dump_json(), encoding='utf-8'); "
            "before_reference = path.read_bytes(); "
            "review_check = validate_extraction_review(revision, "
            "load_extraction_review(reference_path)); "
            "assert review_check['status'] == 'pending_review'; "
            "assert review_check['human_review_authenticated'] is False; "
            "assert path.read_bytes() == before_reference; "
            "from career_intelligence.workflows.extraction_replay import "
            "replay_extraction_reference; "
            "replay = asyncio.run(replay_extraction_reference(revision, reference, provider.path, "
            "limits=config.settings.extraction)); "
            "assert replay['validation']['status'] == 'complete'; "
            "assert replay['comparison']['status'] == 'pending_review'; "
            "assert replay['comparison']['fields'] is None and replay['model_calls'] == 0; "
            "assert replay['fixture']['read_attempts'] == 1; "
            "assert path.read_bytes() == before_reference; "
            "from career_intelligence.workflows.quote_extraction import replay_quote_extraction; "
            "catalog = asyncio.run(replay_quote_extraction(revision, config.settings.extraction)); "
            "wire = catalog['response_template']; "
            "quote = next(q for q in catalog['catalog']['quotes'] "
            "if q['text'] == 'Build models & tools.'); "
            "wire['responsibilities'] = {'items': [{'quote_id': quote['quote_id']}], "
            "'empty_quote_id': None}; "
            "wire_path = Path('quote-wire.json'); "
            "wire_path.write_text(json.dumps(wire), encoding='utf-8'); "
            "resolved = asyncio.run(replay_quote_extraction(revision, config.settings.extraction, "
            "response_path=wire_path)); "
            "assert resolved['status'] == 'complete' and resolved['model_calls'] == 0; "
            "assert resolved['review_required'] and resolved['reviewed_by'] is None; "
            "assert resolved['extraction']['responsibilities']['items'][0]['text'] "
            "== 'Build models & tools.'; "
            "assert path.read_bytes() == before_reference; "
            "from career_intelligence.persistence.cache_retention import prune_extractions; "
            "from career_intelligence.workflows.quote_extraction_local import "
            "extract_quote_ids_local; "
            "from career_intelligence.config import OllamaSettings, InferenceBudgetPolicy; "
            "zero_policy = InferenceBudgetPolicy(schema_version=1, window_id='wheel-quote-denied', "
            "max_calls=0, max_reserved_output_tokens=0); "
            "denied = asyncio.run(extract_quote_ids_local(revision, "
            "OllamaSettings(model='synthetic-model'), config.settings.extraction, "
            "path=path, policy=zero_policy)); "
            "assert denied['status'] == 'budget_exhausted' and denied['provider_attempts'] == 0; "
            "assert denied['budget']['reservation_id'] is None; "
            "assert get_revision(path, job['id']) == revision; "
            "from career_intelligence.shared.cache_retention import CachePruneRequest; "
            "request = CachePruneRequest(before='9999-01-01T00:00:00Z', batch_size=1); "
            "assert prune_extractions(path, request).eligible == 1; "
            "apply_request = request.model_copy(update={'apply': True}); "
            "assert prune_extractions(path, apply_request).deleted == 1; "
            "assert prune_extractions(path, request).scanned == 0; "
            "assert get_revision(path, job['id']) == revision; "
            "from career_intelligence.workflows.matching_cache import matching_with_cache; "
            "from career_intelligence.analysis.matching.service import DIMENSIONS, load_policy; "
            f"policy = load_policy(Path({str(root / 'conf/matching.example.yml')!r})); "
            "fixture = Path('matching-response.json'); "
            "fixture.write_text(json.dumps({'schema_version': 1, "
            "'assessments': dict.fromkeys(DIMENSIONS)}), encoding='utf-8'); "
            "first = asyncio.run(matching_with_cache(path, revision, config.profile, policy, "
            "fixture=fixture, limits=config.settings.matching_proposals)); "
            "second = asyncio.run(matching_with_cache(path, revision, config.profile, policy, "
            "fixture=fixture, limits=config.settings.matching_proposals)); "
            "assert first.cache_status == 'stored' and second.cache_status == 'hit'; "
            "assert second.result.provider_attempts == 0 and second.result.fixture_reads == 1; "
            "assert second.result.draft_review['reviewed_by'] is None; "
            "from career_intelligence.analysis.extraction import extract_revision; "
            "invalid = Path('invalid-extraction.json'); invalid.write_text('{', encoding='utf-8'); "
            "failure = asyncio.run(extract_revision(revision, FixtureProvider(invalid, 131072), "
            "provider_name='fixture', limits=config.settings.extraction)); "
            "assert failure.schema_version == 2 and failure.extraction is None; "
            "assert failure.diagnostic.reason == 'json_invalid'; "
            "from career_intelligence.shared.evidence import source_passage_hints; "
            "hints = source_passage_hints({'description': 'Python required.'}, 1); "
            "assert hints == [{'field': 'description', 'start': 0, 'end': 16, "
            "'text': 'Python required.'}]; "
            "from career_intelligence.persistence.cache_retention import prune_matching_proposals; "
            "private_preview = prune_matching_proposals(path, request); "
            "assert private_preview.cache_kind == 'matching_proposals'; "
            "assert private_preview.eligible == 1 and private_preview.deleted == 0; "
            "assert prune_matching_proposals(path, apply_request).deleted == 1; "
            "assert prune_matching_proposals(path, request).scanned == 0; "
            "assert get_revision(path, job['id']) == revision"
        )
        run(str(python), "-c", cache_smoke, cwd=directory, env=env)
        retention_help = run(
            str(python),
            "-c",
            entry_point_script,
            "cache",
            "prune",
            "--help",
            cwd=directory,
            env=env,
        )
        assert "--apply" in retention_help and "--after-key" in retention_help
        private_retention_help = run(
            str(python),
            "-c",
            entry_point_script,
            "cache",
            "prune-matching",
            "--help",
            cwd=directory,
            env=env,
        )
        assert "--apply" in private_retention_help and "--after-key" in private_retention_help
        budget_help = run(
            str(python),
            "-c",
            entry_point_script,
            "budget",
            "show",
            "--help",
            cwd=directory,
            env=env,
        )
        assert "--config" in budget_help
        budget_smoke = """
import asyncio
from pathlib import Path
from career_intelligence.config import InferenceBudgetPolicy
from career_intelligence.persistence.sqlite import Store
from career_intelligence.persistence.inference_budget import read_budget
from career_intelligence.providers.budgeted import BudgetedProvider
from career_intelligence.providers.contracts import BudgetExhaustedError, ProviderRequest
from career_intelligence.providers.contracts import ProviderResponse
from career_intelligence.providers.usage import ollama_usage
from career_intelligence.workflows.budgets import PersistentBudgetGate
path = Path('budget-smoke.sqlite3')
with Store(path):
    pass
policy = InferenceBudgetPolicy(schema_version=1, window_id='synthetic-wheel',
    max_calls=1, max_reserved_output_tokens=64)
class SyntheticProvider:
    async def generate(self, request):
        return ProviderResponse('{}', ollama_usage(
            b'{"done":true,"prompt_eval_count":10,"eval_count":5}'))
async def check():
    first = PersistentBudgetGate(path, policy, 'extraction')
    response = await BudgetedProvider(SyntheticProvider(), first).generate(
        ProviderRequest('public', 'synthetic', '{}', 64))
    assert response.text == '{}'
    assert first.report.state == 'returned' and first.report.actual_cost is None
    assert first.report.schema_version == 2
    assert first.report.actual_input_tokens == 10 and first.report.actual_output_tokens == 5
    second = PersistentBudgetGate(path, policy, 'matching')
    try:
        await BudgetedProvider(SyntheticProvider(), second).generate(
            ProviderRequest('public', 'synthetic', '{}', 64))
    except BudgetExhaustedError:
        pass
    else:
        raise AssertionError('Exhausted shared budget allowed another attempt')
    usage = read_budget(path, policy)
    assert usage.calls_reserved == 1 and usage.output_tokens_reserved == 64
    assert usage.provider_reported_input_tokens == 10
    assert usage.provider_reported_output_tokens == 5
    assert usage.input_known_reservations == usage.output_known_reservations == 1
asyncio.run(check())
"""
        run(str(python), "-c", budget_smoke, cwd=directory, env=env)
        eligibility_help = run(
            str(python),
            "-c",
            entry_point_script,
            "jobs",
            "eligibility",
            "--help",
            cwd=directory,
            env=env,
        )
        assert "--requirements" in eligibility_help and "--template" in eligibility_help
        matching_help = run(
            str(python),
            "-c",
            entry_point_script,
            "jobs",
            "match",
            "--help",
            cwd=directory,
            env=env,
        )
        assert "--policy" in matching_help and "--review" in matching_help
        assert "--response-fixture" in matching_help
        assert "--ollama" in matching_help
        assert "--cache" in matching_help and "--model-revision" in matching_help
        matching_smoke = (
            "from pathlib import Path; "
            "from career_intelligence.config import load_configuration; "
            "from career_intelligence.analysis.matching.service import "
            "load_policy, matching_template, MatchingReview, assess_matching; "
            f"profile = load_configuration(Path({str(root / 'conf/settings.yml')!r})).profile; "
            f"policy = load_policy(Path({str(root / 'conf/matching.example.yml')!r})); "
            "revision = {'job_id': 'synthetic', 'number': 1, "
            "'fingerprint': 'a' * 64, 'payload': {}}; "
            "document = matching_template(revision, profile, policy); "
            "document.update(reviewed_by='synthetic-wheel-check', reviewed_on='2026-11-28'); "
            "result = assess_matching(revision, profile, policy, "
            "MatchingReview.model_validate(document)); "
            "assert result['status'] == 'insufficient_coverage'; "
            "assert result['overall_score'] is None and len(result['unassessed_dimensions']) == 9"
        )
        run(str(python), "-c", matching_smoke, cwd=directory, env=env)
        proposal_smoke = (
            "import asyncio, json; from pathlib import Path; "
            "from career_intelligence.config import load_configuration; "
            "from career_intelligence.analysis.matching.service import load_policy; "
            "from career_intelligence.analysis.matching.proposals import replay_matching_proposal; "
            f"loaded = load_configuration(Path({str(root / 'conf/settings.yml')!r})); "
            f"policy = load_policy(Path({str(root / 'conf/matching.example.yml')!r})); "
            f"source = json.loads(Path({str(root / 'tests/fixtures/greenhouse/matching.json')!r})"
            ".read_text(encoding='utf-8'))['jobs'][0]; "
            "revision = {'job_id': 'synthetic', 'number': 1, 'fingerprint': 'a' * 64, "
            "'payload': {'description': source['content']}}; "
            "result = asyncio.run(replay_matching_proposal(revision, loaded.profile, policy, "
            f"Path({str(root / 'tests/fixtures/matching/proposal.json')!r}), "
            "limits=loaded.settings.matching_proposals)); "
            "assert result.status == 'complete' and result.review_required; "
            "assert result.draft_review['reviewed_by'] is None; "
            "assert result.draft_review['reviewed_on'] is None"
        )
        run(str(python), "-c", proposal_smoke, cwd=directory, env=env)
        sharing_guard = (
            "import asyncio; from pathlib import Path; "
            "from career_intelligence.config import load_configuration, OllamaSettings; "
            "from career_intelligence.analysis.matching.service import load_policy; "
            "from career_intelligence.analysis.matching.proposals import propose_matching_local; "
            f"loaded = load_configuration(Path({str(root / 'conf/settings.yml')!r})); "
            f"policy = load_policy(Path({str(root / 'conf/matching.example.yml')!r})); "
            "revision = {'job_id': 'synthetic', 'number': 1, 'fingerprint': 'a' * 64, "
            "'payload': {}}; "
            "result = asyncio.run(propose_matching_local(revision, loaded.profile, policy, "
            "settings=OllamaSettings(model='synthetic:local'), "
            "sharing=loaded.settings.matching_local, "
            "limits=loaded.settings.matching_proposals)); "
            "assert result.status == 'profile_sharing_disabled'; "
            "assert result.provider_attempts == 0 and result.input_sha256 is None"
        )
        run(str(python), "-c", sharing_guard, cwd=directory, env=env)
        ranking_help = run(
            str(python),
            "-c",
            entry_point_script,
            "jobs",
            "rank",
            "--help",
            cwd=directory,
            env=env,
        )
        assert "--policy" in ranking_help and "--review" in ranking_help
        ranking_smoke = (
            "from pathlib import Path; "
            "from career_intelligence.config import load_configuration; "
            "from career_intelligence.analysis.matching.service import load_policy, "
            "matching_template, MatchingReview; "
            "from career_intelligence.analysis.matching.ranking import rank_matching; "
            f"profile = load_configuration(Path({str(root / 'conf/settings.yml')!r})).profile; "
            f"policy = load_policy(Path({str(root / 'conf/matching.example.yml')!r})); "
            "revision = {'job_id': 'synthetic', 'number': 1, "
            "'fingerprint': 'a' * 64, 'payload': {}}; "
            "document = matching_template(revision, profile, policy); "
            "document.update(reviewed_by='synthetic-wheel-check', reviewed_on='2026-11-29'); "
            "result = rank_matching({'synthetic': revision}, profile, policy, "
            "[MatchingReview.model_validate(document)]); "
            "assert result['status'] == 'complete' and result['ranked_count'] == 0; "
            "assert len(result['unranked']) == 1"
        )
        run(str(python), "-c", ranking_smoke, cwd=directory, env=env)
        pay_help = run(
            str(python),
            "-c",
            entry_point_script,
            "jobs",
            "compensation",
            "--help",
            cwd=directory,
            env=env,
        )
        assert "--template" in pay_help and "--review" in pay_help
        assert "--compare-policy" in pay_help
        assert "--packages-template" in pay_help and "--packages-review" in pay_help
        pay_smoke = (
            "from career_intelligence.analysis.compensation.service import compensation_template, "
            "CompensationReview, assess_compensation; "
            "revision = {'job_id': 'synthetic', 'number': 1, "
            "'fingerprint': 'a' * 64, 'payload': {}}; "
            "document = compensation_template(revision); "
            "document.update(reviewed_by='synthetic-wheel-check', reviewed_on='2026-11-29'); "
            "result = assess_compensation(revision, CompensationReview.model_validate(document)); "
            "assert result['employer_components'] is None and result['benchmarks'] is None; "
            "assert result['employer_disclosed_total_ids'] == []"
        )
        run(str(python), "-c", pay_smoke, cwd=directory, env=env)
        compare_smoke = (
            "from pathlib import Path; from career_intelligence.config import load_configuration; "
            "from career_intelligence.analysis.compensation.service import "
            "compensation_template, CompensationReview; "
            "from career_intelligence.analysis.compensation.comparison import "
            "compare_compensation, load_comparison_policy; "
            f"profile = load_configuration(Path({str(root / 'conf/settings.yml')!r})).profile; "
            "revision = {'job_id': 'synthetic', 'number': 1, "
            "'fingerprint': 'a' * 64, 'payload': {}}; "
            "document = compensation_template(revision); "
            "document.update(reviewed_by='synthetic-wheel-check', reviewed_on='2026-11-29'); "
            "policy = load_comparison_policy(Path("
            f"{str(root / 'conf/compensation-comparison.example.yml')!r})); "
            "result = compare_compensation(revision, CompensationReview.model_validate(document), "
            "profile, policy); assert result['summary'] == 'no_disclosed_total'; "
            "assert result['totals'] == []"
        )
        run(str(python), "-c", compare_smoke, cwd=directory, env=env)
        packages_smoke = (
            "from career_intelligence.analysis.compensation.service import "
            "compensation_template, CompensationReview; "
            "from career_intelligence.analysis.compensation.packages import "
            "package_template, PackageReview, reconcile_packages; "
            "text = 'Synthetic total includes base.'; "
            "revision = {'job_id': 'synthetic', 'number': 1, "
            "'fingerprint': 'a' * 64, 'payload': {'description': text}}; "
            "quote = {'text': text, 'evidence': {'field': 'description', "
            "'start': 0, 'end': len(text)}}; "
            "common = {'unit': 'money', 'currency': 'EUR', 'period': 'annual', "
            "'tax_basis': 'gross', 'certainty': 'guaranteed', 'reference_date': '2026-11-29', "
            "'source': quote}; "
            "document = compensation_template(revision); "
            "document.update(reviewed_by='synthetic-wheel-check', reviewed_on='2026-11-29', "
            "employer_components=[{**common, 'id': 'total', 'kind': 'total_compensation', "
            "'minimum': '100000', 'maximum': '100000'}, "
            "{**common, 'id': 'base', 'kind': 'base_salary', "
            "'minimum': '80000', 'maximum': '80000'}]); "
            "compensation = CompensationReview.model_validate(document); "
            "packages = package_template(revision, compensation); "
            "packages.update(reviewed_by='synthetic-wheel-check', reviewed_on='2026-11-29', "
            "packages=[{'id': 'a', 'label': 'Synthetic option', 'source': quote, "
            "'total': {'component_id': 'total', 'source': quote}, "
            "'members': [{'component_id': 'base', 'source': quote}]}]); "
            "result = reconcile_packages(revision, compensation, "
            "PackageReview.model_validate(packages)); "
            "assert result['packages'][0]['member_checks'][0]['status'] "
            "== 'no_proven_individual_conflict'; "
            "assert result['compensation_assessment']['employer_disclosed_total_ids'] == ['total']"
        )
        run(str(python), "-c", packages_smoke, cwd=directory, env=env)
        dependency_check = (
            "import importlib.util; from importlib.metadata import distribution; "
            "assert any('langchain-ollama' in item for item in "
            "distribution('career-intelligence').requires); "
            "assert (importlib.util.find_spec('langchain_ollama') is not None) "
            f"== {bool(args.extra == 'ollama')!r}; "
            "assert (importlib.util.find_spec('streamlit') is not None) "
            f"== {bool(args.extra == 'dashboard')!r}; "
            "assert (importlib.util.find_spec('fastapi') is not None) "
            f"== {bool(args.extra == 'api')!r}"
        )
        run(str(python), "-c", dependency_check, cwd=directory, env=env)
        run(str(python), "-m", "career_intelligence.ui", "--help", cwd=directory, env=env)
        run(str(python), "-m", "career_intelligence.api", "--help", cwd=directory, env=env)
        dashboard_smoke = (
            "import os; from pathlib import Path; "
            "from dataclasses import replace; "
            "from career_intelligence.config import load_configuration; "
            "from career_intelligence.workflows.opportunities import opportunities; "
            "from career_intelligence.shared.opportunities import OpportunityQuery; "
            f"loaded = load_configuration(Path({str(root / 'conf/settings.yml')!r})); "
            "path = Path('cache-smoke.sqlite3').resolve(); before = path.read_bytes(); "
            "settings = loaded.settings.model_copy(update={'database_path': path}); "
            "loaded = replace(loaded, settings=settings); "
            "assert opportunities(loaded, OpportunityQuery()).total == 2; "
            "assert path.read_bytes() == before; "
        )
        if args.extra == "dashboard":
            dashboard_smoke += (
                "import json, career_intelligence.ui; "
                "from streamlit.testing.v1 import AppTest; "
                "config_path = Path('dashboard.local.yml').resolve(); "
                "config_path.write_text(json.dumps(settings.model_dump(mode='json')), "
                "encoding='utf-8'); "
                "os.environ['CAREER_DASHBOARD_CONFIG'] = str(config_path); "
                "os.environ['STREAMLIT_BROWSER_GATHER_USAGE_STATS'] = 'false'; "
                "app_path = Path(career_intelligence.ui.__file__).with_name('dashboard.py'); "
                "app = AppTest.from_file(str(app_path)); "
                "app.session_state['navigation'] = 'opportunities'; "
                "app.session_state['opportunity_view'] = 'all'; app.run(timeout=30); "
                "assert not app.exception and not app.error; "
                "assert app.metric[0].value == '2'; "
                "assert path.read_bytes() == before"
            )
        run(str(python), "-c", dashboard_smoke, cwd=directory, env=env)
        if args.extra == "api":
            api_smoke = dashboard_smoke + (
                "import asyncio, httpx, json; from career_intelligence.api.app import create_app; "
                "from career_intelligence.workflows.profile import initialize_workspace; "
                "source = Path('api-settings.yml').resolve(); "
                "source.write_text(json.dumps(settings.model_dump(mode='json')), "
                "encoding='utf-8'); "
                "config = initialize_workspace(source, Path('api-smoke.local')); "
                "token = 'synthetic-installed-wheel-00000000000000'; "
                "app = create_app(lambda: load_configuration(config), session_token=token, "
                "profile_config=config, edit_profile=True); "
                "\nasync def check_api():\n"
                "    transport = httpx.ASGITransport(app=app, client=('127.0.0.1', 1234))\n"
                "    async with httpx.AsyncClient(transport=transport, "
                "base_url='http://127.0.0.1:8765') as client:\n"
                "        assert (await client.get('/api/v1/capabilities')).status_code == 401\n"
                "        session = await client.post('/api/v1/session', headers={"
                "'Origin': 'http://127.0.0.1:8765', 'X-Career-Bootstrap': token})\n"
                "        assert session.status_code == 200\n"
                "        client.headers['X-Career-Context'] = session.json()['context_id']\n"
                "        client.headers['Origin'] = 'http://127.0.0.1:8765'\n"
                "        result = await client.get('/api/v1/opportunities?decision=all')\n"
                "        assert result.status_code == 200 and result.json()['total'] == 2\n"
                "        assert 'source_html' not in result.text\n"
                "        assert path.read_bytes() == before\n"
                "        root = '/api/v1/search/drafts'\n"
                "        draft = (await client.post(root, json={"
                "'message': 'Research Engineer in Berlin'})).json()\n"
                "        endpoint = root + '/' + draft['draft_id']\n"
                "        draft = (await client.post(endpoint + '/preview', json={"
                "'revision': draft['revision'], 'values': draft['values']})).json()\n"
                "        assert path.read_bytes() == before\n"
                "        result = await client.post(endpoint + '/confirm', json={"
                "'revision': draft['revision'], 'preview_id': draft['preview_id'], "
                "'confirmed': True})\n"
                "        assert result.status_code == 200 and result.json()['status'] == 'saved'\n"
                "        prefs = load_configuration(config).profile.preferences\n"
                "        assert prefs.locations == ['Berlin']\n"
                "        assert path.read_bytes() == before\n"
                "        result = await client.post(endpoint + '/refilter', json={"
                "'revision': result.json()['revision']})\n"
                "        assert result.status_code == 200\n"
                "        assert result.json()['status'] == 'refiltered'\n"
                "asyncio.run(check_api())\n"
            )
            run(str(python), "-c", api_smoke, cwd=directory, env=env)
        profile_smoke = (
            "import json, os; from pathlib import Path; "
            "from career_intelligence.workflows.profile import initialize_workspace, "
            "read_snapshot, preview_profile, save_profile; "
            f"source = Path({str(root / 'conf/settings.yml')!r}); "
            "config = initialize_workspace(source, Path('profile-smoke.local')); "
            "snapshot = read_snapshot(config); candidate = json.loads(snapshot.profile_json); "
            "candidate['preferences']['availability'] = '2027-07'; "
            "preview = preview_profile(snapshot, candidate, enabled=True); "
            "save_profile(preview, confirmed=True, enabled=True); "
            "assert read_snapshot(config).loaded.profile.preferences.availability == '2027-07'; "
        )
        if args.extra == "dashboard":
            profile_smoke += (
                "import career_intelligence.ui; from streamlit.testing.v1 import AppTest; "
                "os.environ['CAREER_DASHBOARD_CONFIG'] = str(config.resolve()); "
                "os.environ['CAREER_DASHBOARD_EDIT_PROFILE'] = '1'; "
                "os.environ['STREAMLIT_BROWSER_GATHER_USAGE_STATS'] = 'false'; "
                "app_path = Path(career_intelligence.ui.__file__).with_name('dashboard.py'); "
                "app = AppTest.from_file(str(app_path)); "
                "app.session_state['navigation'] = 'profile'; app.run(timeout=30); "
                "assert not app.exception and not app.error; "
                "assert any(field.value == '2027-07' for field in app.text_input); "
                "app.sidebar.radio(key='navigation').set_value('assistant').run(timeout=30); "
                "assert not app.exception and not app.error and app.chat_input"
            )
        run(str(python), "-c", profile_smoke, cwd=directory, env=env)
    print("Built wheel installs and validates configuration outside the repository.")


if __name__ == "__main__":
    main()
