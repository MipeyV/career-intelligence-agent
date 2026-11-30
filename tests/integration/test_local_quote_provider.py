"""Real approved SDK with synthetic bounded HTTP, never a daemon/model-quality test."""

import asyncio
import hashlib
import json

import httpx
import pytest

pytest.importorskip("langchain_ollama", reason="Optional ollama extra is not installed")

from career_intelligence.analysis.extraction import JobExtraction
from career_intelligence.config import ExtractionLimits, InferenceBudgetPolicy, OllamaSettings
from career_intelligence.persistence.inference_budget import read_budget
from career_intelligence.persistence.sqlite import Store
from career_intelligence.workflows.quote_extraction_local import extract_quote_ids_local


class Transport(httpx.AsyncBaseTransport):
    def __init__(self, path, policy, mode="valid"):
        self.path, self.policy, self.mode = path, policy, mode
        self.requests = []
        self.closed = False
        self.chat_payload = None

    async def handle_async_request(self, request):
        assert read_budget(self.path, self.policy).calls_reserved == 1
        body = json.loads(request.content)
        self.requests.append((request.url.path, body))
        assert "authorization" not in request.headers
        if request.url.path == "/api/show":
            data = {"model_info": {"synthetic": "example"}, "capabilities": ["completion"]}
            if self.mode == "remote":
                data["remote_model"] = "PRIVATE_REMOTE_MODEL"
            return httpx.Response(200, json=data)
        assert request.url.path == "/api/chat"
        user = json.loads(body["messages"][-1]["content"])
        assert set(user) == {"source", "quotes", "catalog_sha256"}
        assert "PRIVATE_" not in json.dumps(user)
        assert body["format"]["properties"]["catalog_sha256"]["const"] == user["catalog_sha256"]
        assert body["format"]["$defs"]["QuoteSelection"]["properties"]["quote_id"]["enum"] == [
            q["quote_id"] for q in user["quotes"]
        ]
        assert body["options"]["num_predict"] == 128
        assert body["keep_alive"] == 0 and not body.get("tools")
        wire = {
            "schema_version": 1,
            "catalog_sha256": user["catalog_sha256"],
            **dict.fromkeys(JobExtraction.model_fields),
        }
        wire["technical_skills"] = {
            "items": [{"quote_id": user["quotes"][0]["quote_id"]}],
            "empty_quote_id": None,
        }
        if self.mode == "id":
            wire["technical_skills"]["items"][0]["quote_id"] = "q999"
        if self.mode == "catalog":
            wire["catalog_sha256"] = "b" * 64
        if self.mode == "extra":
            wire["PRIVATE_EXTRA"] = "PRIVATE_VALUE"
        content = "{PRIVATE_JSON" if self.mode == "json" else json.dumps(wire)
        data = {
            "model": "synthetic-model",
            "done": True,
            "done_reason": "stop",
            "message": {"role": "assistant", "content": content},
            "prompt_eval_count": 10,
            "eval_count": 5,
        }
        if self.mode == "length":
            data["done_reason"] = "length"
        if self.mode == "unknown_stop":
            data["done_reason"] = "PRIVATE_STOP"
        if self.mode == "tool":
            data["message"]["tool_calls"] = [
                {"function": {"name": "PRIVATE_TOOL", "arguments": {}}}
            ]
        if self.mode == "invalid_usage":
            data["eval_count"] = True
        if self.mode == "missing_usage":
            data.pop("prompt_eval_count")
            data.pop("eval_count")
        if self.mode == "http":
            return httpx.Response(503, json={"error": "PRIVATE_PROVIDER"})
        response = httpx.Response(200, json=data)
        self.chat_payload = response.content
        return response

    async def aclose(self):
        self.closed = True


def prepare(tmp_path, mode):
    path = tmp_path / "sdk-quotes.sqlite3"
    with Store(path):
        pass
    policy = InferenceBudgetPolicy(
        schema_version=1,
        window_id="synthetic-sdk-quotes",
        max_calls=1,
        max_reserved_output_tokens=128,
    )
    transport = Transport(path, policy, mode)
    source = {
        "job_id": "synthetic",
        "number": 1,
        "fingerprint": "a" * 64,
        "payload": {
            "title": "Engineer",
            "location": None,
            "description": "Python required.",
            "raw_record": {"secret": "PRIVATE_RAW"},
            "official_application_url": "https://example.invalid/PRIVATE_URL",
        },
    }
    return source, path, policy, transport


@pytest.mark.parametrize(
    "mode,status,reason,state",
    [
        ("valid", "complete", None, "returned"),
        ("id", "invalid_output", "unknown_quote_id", "returned"),
        ("catalog", "invalid_output", "catalog_mismatch", "returned"),
        ("extra", "invalid_output", "schema_invalid", "returned"),
        ("json", "invalid_output", "json_invalid", "returned"),
        ("length", "invalid_output", "generation_length", "failed"),
        ("unknown_stop", "invalid_output", "generation_incomplete", "failed"),
        ("tool", "invalid_output", "tool_calls", "failed"),
        ("http", "provider_unavailable", None, "failed"),
        ("remote", "provider_unavailable", None, "failed"),
    ],
)
def test_real_sdk_transmits_catalog_schema_and_preserves_safe_failures_and_usage(
    tmp_path, monkeypatch, mode, status, reason, state
):
    source, path, policy, transport = prepare(tmp_path, mode)
    monkeypatch.setenv("OLLAMA_API_KEY", "PRIVATE_AMBIENT_KEY")
    monkeypatch.setenv("LANGCHAIN_TRACING_V2", "true")
    report = asyncio.run(
        extract_quote_ids_local(
            source,
            OllamaSettings(model="synthetic-model"),
            ExtractionLimits(max_output_tokens=128),
            path=path,
            policy=policy,
            transport=transport,
        )
    )
    assert report["status"] == status and report["reason"] == reason
    assert report["budget"]["state"] == state and report["provider_attempts"] == 1
    assert transport.closed and len(transport.requests) == (1 if mode == "remote" else 2)
    if mode not in {"http", "remote"}:
        assert report["budget"]["actual_input_tokens"] == 10
        assert report["budget"]["actual_output_tokens"] == 5
        assert (
            report["budget"]["provider_usage"]["response_sha256"]
            == hashlib.sha256(transport.chat_payload).hexdigest()
        )
    if status == "complete":
        assert report["extraction"]["technical_skills"]["items"][0]["text"] == "Python required."
        assert report["reviewed_by"] is report["reviewed_on"] is None
    else:
        assert report["extraction"] is None
    assert report["budget"]["actual_cost"] is None and "PRIVATE_" not in json.dumps(report)
    assert read_budget(path, policy).calls_reserved == 1


@pytest.mark.parametrize(
    "mode,usage_status", [("invalid_usage", "invalid"), ("missing_usage", "missing")]
)
def test_absent_or_invalid_raw_counters_never_become_requested_limits(tmp_path, mode, usage_status):
    source, path, policy, transport = prepare(tmp_path, mode)
    report = asyncio.run(
        extract_quote_ids_local(
            source,
            OllamaSettings(model="synthetic-model"),
            ExtractionLimits(max_output_tokens=128),
            path=path,
            policy=policy,
            transport=transport,
        )
    )
    assert report["status"] == "complete" and transport.closed
    assert report["budget"]["provider_usage"]["status"] == usage_status
    assert (
        report["budget"]["actual_input_tokens"] is report["budget"]["actual_output_tokens"] is None
    )
    assert read_budget(path, policy).output_tokens_reserved == 128


def test_returned_text_size_failure_keeps_observations_and_reserved_ceiling(tmp_path):
    source, path, policy, transport = prepare(tmp_path, "valid")
    report = asyncio.run(
        extract_quote_ids_local(
            source,
            OllamaSettings(model="synthetic-model"),
            ExtractionLimits(max_output_tokens=128, max_output_bytes=1),
            path=path,
            policy=policy,
            transport=transport,
        )
    )
    assert report["status"] == "output_limit" and transport.closed
    assert report["returned_text_sha256"] is None and report["extraction"] is None
    assert report["budget"]["state"] == "returned" and report["budget"]["actual_output_tokens"] == 5
    assert read_budget(path, policy).output_tokens_reserved == 128
