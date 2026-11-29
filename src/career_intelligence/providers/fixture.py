"""Bounded offline response replay without inference."""

from dataclasses import dataclass
from pathlib import Path

from career_intelligence.providers.contracts import OutputLimitError, ProviderRequest


@dataclass(frozen=True)
class FixtureProvider:
    path: Path
    max_bytes: int

    async def generate(self, request: ProviderRequest) -> str:
        with self.path.open("rb") as stream:
            payload = stream.read(self.max_bytes + 1)
        if len(payload) > self.max_bytes:
            raise OutputLimitError
        return payload.decode("utf-8")
