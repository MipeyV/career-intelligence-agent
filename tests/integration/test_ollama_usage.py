import asyncio
import hashlib
import json

import httpx
import pytest

pytest.importorskip("langchain_ollama", reason="Optional ollama extra is not installed")

from career_intelligence.analysis.extraction import JobExtraction, extract_revision
from career_intelligence.config import ExtractionLimits, InferenceBudgetPolicy, OllamaSettings
from career_intelligence.persistence.inference_budget import read_budget
from career_intelligence.persistence.sqlite import Store
from career_intelligence.providers.budgeted import BudgetedProvider
from career_intelligence.providers.contracts import ProviderRequest
from career_intelligence.providers.ollama import OllamaProvider
from career_intelligence.workflows.budgets import PersistentBudgetGate


def chat(**updates):
    return {
        "model": "synthetic-model",
        "done": True,
        "done_reason": "stop",
        "message": {
            "role": "assistant",
            "content": json.dumps(dict.fromkeys(JobExtraction.model_fields)),
        },
        "prompt_eval_count": 10,
        "eval_count": 5,
        **updates,
    }


class Transport(httpx.AsyncBaseTransport):
    def __init__(self, response, *, status=200):
        self.response = response
        self.status = status
        self.payload = None
        self.closed = False

    async def handle_async_request(self, request):
        if request.url.path == "/api/show":
            return httpx.Response(
                200,
                json={
                    "model_info": {"synthetic": "example"},
                    "capabilities": ["completion"],
                    "done": True,
                    "prompt_eval_count": 999,
                },
            )
        response = httpx.Response(self.status, json=self.response)
        self.payload = response.content
        return response

    async def aclose(self):
        self.closed = True


def setup(tmp_path, response, *, status=200, limits=None):
    path = tmp_path / "ollama-usage.sqlite3"
    with Store(path):
        pass
    policy = InferenceBudgetPolicy(
        schema_version=1,
        window_id="synthetic-usage",
        max_calls=10,
        max_reserved_output_tokens=100000,
    )
    transport = Transport(response, status=status)
    limits = limits or ExtractionLimits()
    provider = OllamaProvider(OllamaSettings(model="synthetic-model"), limits, transport)
    gate = PersistentBudgetGate(path, policy, "extraction")
    return path, policy, transport, limits, provider, gate


def run(prepared):
    path, policy, transport, limits, provider, gate = prepared
    source = {
        "job_id": "synthetic",
        "number": 1,
        "fingerprint": "a" * 64,
        "payload": {"title": "Engineer", "description": "Public synthetic posting."},
    }
    result = asyncio.run(
        extract_revision(
            source, BudgetedProvider(provider, gate), provider_name="ollama", limits=limits
        )
    )
    return result, gate.report, read_budget(path, policy), transport


@pytest.mark.parametrize(
    "patch,status,inputs,outputs",
    [
        ({}, "complete", 10, 5),
        ({"prompt_eval_count": 0, "eval_count": 0}, "complete", 0, 0),
        ({"prompt_eval_count": None}, "partial", None, 5),
        ({"eval_count": None}, "partial", 10, None),
        ({"prompt_eval_count": None, "eval_count": None}, "missing", None, None),
    ],
)
def test_raw_counters_preserve_zero_and_partial_values_before_sdk_conversion(
    patch, status, inputs, outputs, tmp_path
):
    result, report, usage, transport = run(setup(tmp_path, chat(**patch)))
    assert result.status == "complete" and transport.closed
    assert (
        report.provider_usage.status,
        report.actual_input_tokens,
        report.actual_output_tokens,
    ) == (status, inputs, outputs)
    assert report.provider_usage.response_sha256 == hashlib.sha256(transport.payload).hexdigest()
    assert (
        usage.provider_reported_input_tokens == inputs
        and usage.provider_reported_output_tokens == outputs
    )
    assert usage.calls_reserved == 1 and usage.output_tokens_reserved == 4096
    assert report.actual_cost is None


@pytest.mark.parametrize("value", [True, False, "10", 10.0, -1, 1000000000001])
def test_sdk_coercion_cannot_make_bad_raw_usage_valid(value, tmp_path):
    _, report, usage, transport = run(setup(tmp_path, chat(prompt_eval_count=value)))
    assert transport.closed and report.provider_usage.status == "invalid"
    assert report.actual_input_tokens is report.actual_output_tokens is None
    assert usage.invalid_usage_reservations == 1 and report.actual_cost is None


@pytest.mark.parametrize("mode", ["invalid_text", "truncated", "output_limit", "tools"])
def test_usage_survives_rejected_content_without_accepting_any_extracted_facts(mode, tmp_path):
    response = chat()
    if mode == "invalid_text":
        response["message"]["content"] = "not JSON"
    elif mode == "truncated":
        response["done_reason"] = "length"
    elif mode == "tools":
        response["message"]["tool_calls"] = [{"function": {"name": "forbidden", "arguments": {}}}]
    limits = ExtractionLimits(max_output_bytes=1) if mode == "output_limit" else ExtractionLimits()
    result, report, usage, transport = run(setup(tmp_path, response, limits=limits))
    assert result.status != "complete" and result.extraction is None and transport.closed
    reason = {
        "invalid_text": "json_invalid",
        "truncated": "generation_length",
        "tools": "tool_calls",
    }.get(mode)
    assert (result.diagnostic.reason if result.diagnostic else None) == reason
    assert report.actual_input_tokens == 10 and report.actual_output_tokens == 5
    assert usage.provider_reported_output_tokens == 5 and usage.output_tokens_reserved == 4096


def test_reported_overrun_does_not_rewrite_reserved_quota(tmp_path):
    result, report, usage, _ = run(setup(tmp_path, chat(eval_count=4097)))
    assert result.status == "complete" and report.output_cap_exceeded is True
    assert usage.provider_reported_output_tokens == 4097 and usage.output_tokens_reserved == 4096


def test_preflight_and_model_content_cannot_supply_chat_counters(tmp_path):
    response = chat(prompt_eval_count=None, eval_count=None)
    response["message"]["content"] = '{"prompt_eval_count":999,"eval_count":999}'
    result, report, _, _ = run(setup(tmp_path, response))
    assert result.status == "invalid_output" and report.provider_usage.status == "missing"
    assert report.actual_input_tokens is report.actual_output_tokens is None


def test_failed_http_response_has_no_usage_observation(tmp_path):
    result, report, usage, transport = run(setup(tmp_path, chat(), status=500))
    assert result.status == "provider_unavailable" and transport.closed
    assert report.provider_usage is None and usage.observed_usage_reservations == 0


def test_cancellation_after_response_preserves_usage_and_client_cleanup(tmp_path, monkeypatch):
    from ollama import AsyncClient

    path, policy, transport, _, provider, gate = setup(tmp_path, chat())

    async def scenario():
        closed = asyncio.Event()
        original = AsyncClient.close

        async def close_then_wait(self):
            await original(self)
            closed.set()
            await asyncio.Event().wait()

        monkeypatch.setattr(AsyncClient, "close", close_then_wait)
        task = asyncio.create_task(
            BudgetedProvider(provider, gate).generate(
                ProviderRequest("public", "synthetic", "{}", 4096)
            )
        )
        await asyncio.wait_for(closed.wait(), timeout=3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert gate.report.state == "cancelled" and transport.closed
        assert gate.report.actual_input_tokens == 10 and gate.report.actual_output_tokens == 5

    asyncio.run(scenario())
    assert read_budget(path, policy).provider_reported_output_tokens == 5


def test_concurrent_generations_keep_observations_bound_to_their_own_response(tmp_path):
    path, policy, _, limits, _, _ = setup(tmp_path, chat())

    class ParallelTransport(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            if request.url.path == "/api/show":
                return httpx.Response(
                    200,
                    json={"model_info": {"synthetic": "example"}, "capabilities": ["completion"]},
                )
            content = json.loads(request.content)["messages"][1]["content"]
            await asyncio.sleep(0)
            return httpx.Response(200, json=chat(prompt_eval_count=10 if content == "a" else 20))

    provider = OllamaProvider(OllamaSettings(model="synthetic-model"), limits, ParallelTransport())

    async def scenario():
        gates = [PersistentBudgetGate(path, policy, "extraction") for _ in range(2)]
        await asyncio.gather(
            *[
                BudgetedProvider(provider, gate).generate(
                    ProviderRequest("public", content, "{}", 64)
                )
                for gate, content in zip(gates, ["a", "b"], strict=True)
            ]
        )
        assert [gate.report.actual_input_tokens for gate in gates] == [10, 20]
        assert (
            gates[0].report.provider_usage.response_sha256
            != gates[1].report.provider_usage.response_sha256
        )

    asyncio.run(scenario())
    usage = read_budget(path, policy)
    assert usage.provider_reported_input_tokens == 30 and usage.calls_reserved == 2


@pytest.mark.parametrize("client", ["sync", "async"])
def test_cleanup_failure_keeps_observed_counts_and_attempts_transport_close(
    client, tmp_path, monkeypatch
):
    from ollama import AsyncClient, Client

    if client == "sync":
        original = Client.close

        def failing_close(self):
            original(self)
            raise RuntimeError("PRIVATE_CLEANUP")

        monkeypatch.setattr(Client, "close", failing_close)
    else:
        original = AsyncClient.close

        async def failing_close(self):
            await original(self)
            raise RuntimeError("PRIVATE_CLEANUP")

        monkeypatch.setattr(AsyncClient, "close", failing_close)
    result, report, usage, transport = run(setup(tmp_path, chat()))
    assert result.status == "provider_unavailable" and transport.closed
    assert report.actual_input_tokens == 10 and report.actual_output_tokens == 5
    assert usage.calls_reserved == 1 and report.actual_cost is None
