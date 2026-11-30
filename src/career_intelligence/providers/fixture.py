"""Bounded offline response replay without inference."""

from dataclasses import dataclass, field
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


@dataclass
class SnapshotFixtureProvider:
    """Single-use bounded replay with the exact bytes/request retained in memory."""

    path: Path
    max_bytes: int
    read_attempts: int = field(default=0, init=False)
    payload: bytes | None = field(default=None, init=False, repr=False)
    request: ProviderRequest | None = field(default=None, init=False, repr=False)

    def __post_init__(self):
        if type(self.max_bytes) is not int or not 1 <= self.max_bytes <= 1_048_576:
            raise ValueError("Fixture byte limit must be between 1 byte and 1 MiB")

    async def generate(self, request: ProviderRequest) -> str:
        if self.read_attempts:
            raise RuntimeError("Fixture snapshot is single-use")
        self.request = request
        self.read_attempts = 1
        with self.path.open("rb") as stream:
            self.payload = stream.read(self.max_bytes + 1)
        if len(self.payload) > self.max_bytes:
            raise OutputLimitError
        return self.payload.decode("utf-8")
