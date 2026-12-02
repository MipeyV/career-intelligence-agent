"""Keep infrastructure and optional SDKs out of deterministic domain services."""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).resolve().parents[2] / "src/career_intelligence"
BOUNDARIES = {
    "shared": ("shared",),
    "config": ("shared",),
    "collection": ("collection", "config", "shared"),
    "analysis": ("analysis", "collection.models", "config", "shared", "providers.contracts"),
    "providers": ("providers", "config", "shared"),
    "persistence": ("persistence", "collection.models", "analysis.filtering", "config", "shared"),
    "workflows": ("analysis", "config", "providers", "persistence", "shared"),
    "ui": ("ui", "config", "shared", "workflows.opportunities", "workflows.profile"),
    "api": ("api", "config", "shared", "workflows.opportunities", "workflows.profile"),
}
PROPOSALS = "analysis.matching.proposals"
OPTIONAL_SDKS = ("langchain_core", "langchain_ollama", "langsmith", "ollama")


def imports(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            # Absolute imports make package boundaries explicit, including lazy imports.
            assert node.level == 0, f"Use an absolute import in {path.relative_to(PACKAGE)}"
            if node.module == "career_intelligence":
                yield from (f"{node.module}.{alias.name}" for alias in node.names)
            elif node.module:
                yield node.module


def within(module, prefix):
    return module == prefix or module.startswith(prefix + ".")


@pytest.mark.parametrize("layer,allowed", BOUNDARIES.items())
def test_internal_imports_respect_responsibilities(layer, allowed):
    violations = []
    for path in PACKAGE.rglob("*.py"):
        module = ".".join(path.relative_to(PACKAGE).with_suffix("").parts)
        if not within(module, layer):
            continue
        destinations = allowed
        if module == PROPOSALS:
            # This orchestration explicitly selects fixture/local inference adapters.
            destinations += ("providers.fixture", "providers.ollama", "providers.budgeted")
        if module == "workflows.quote_extraction_local":
            # This entry point owns a fresh persistent gate for each local invocation.
            destinations += ("workflows.budgets",)
        for dependency in imports(path):
            if dependency.startswith("career_intelligence."):
                internal = dependency.removeprefix("career_intelligence.")
                if not any(within(internal, prefix) for prefix in destinations):
                    violations.append(f"{module} -> {internal}")
    assert not violations, "\n".join(violations)


def test_optional_sdk_imports_stay_inside_the_ollama_adapter():
    violations = []
    for path in PACKAGE.rglob("*.py"):
        if path == PACKAGE / "providers/ollama.py":
            continue
        for dependency in imports(path):
            if any(within(dependency, sdk) for sdk in OPTIONAL_SDKS):
                violations.append(f"{path.relative_to(PACKAGE)} -> {dependency}")
    assert not violations, "\n".join(violations)


def test_optional_ui_framework_stays_inside_dashboard_adapter():
    for path in PACKAGE.rglob("*.py"):
        if path not in {
            PACKAGE / name
            for name in ("ui/dashboard.py", "ui/profile.py", "ui/assistant.py", "ui/icons.py")
        }:
            assert not any(within(dependency, "streamlit") for dependency in imports(path))


def test_optional_http_frameworks_stay_inside_api_adapter():
    for path in PACKAGE.rglob("*.py"):
        if "api" not in path.relative_to(PACKAGE).parts:
            assert not any(
                within(dependency, framework)
                for dependency in imports(path)
                for framework in ("fastapi", "starlette", "uvicorn")
            )
