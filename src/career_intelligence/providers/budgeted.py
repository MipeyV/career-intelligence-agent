"""Reserve before provider execution; never release quota after an attempt starts."""

import asyncio
from dataclasses import dataclass

from career_intelligence.providers.contracts import BudgetGate, ProviderRequest, StructuredProvider
from career_intelligence.providers.usage import reported_usage


@dataclass(frozen=True)
class BudgetedProvider:
    provider: StructuredProvider
    gate: BudgetGate

    async def generate(self, request: ProviderRequest):
        self.gate.reserve(request)
        try:
            response = await self.provider.generate(request)
        except asyncio.CancelledError as exc:
            self.gate.finish("cancelled", reported_usage(exc))
            raise
        except Exception as exc:
            self.gate.finish("failed", reported_usage(exc))
            raise
        self.gate.finish("returned", reported_usage(response))
        return response
