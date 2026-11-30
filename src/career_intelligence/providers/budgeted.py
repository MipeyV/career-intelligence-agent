"""Reserve before provider execution; never release quota after an attempt starts."""

import asyncio
from dataclasses import dataclass

from career_intelligence.providers.contracts import BudgetGate, ProviderRequest, StructuredProvider


@dataclass(frozen=True)
class BudgetedProvider:
    provider: StructuredProvider
    gate: BudgetGate

    async def generate(self, request: ProviderRequest) -> str:
        self.gate.reserve(request)
        try:
            response = await self.provider.generate(request)
        except asyncio.CancelledError:
            self.gate.finish("cancelled")
            raise
        except Exception:
            self.gate.finish("failed")
            raise
        self.gate.finish("returned")
        return response
