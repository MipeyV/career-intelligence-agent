"""Single-invocation gates; ledger holds caps, hashes and nullable provider counters."""

from dataclasses import asdict
from datetime import UTC, datetime

from career_intelligence.config import InferenceBudgetPolicy
from career_intelligence.persistence.inference_budget import finish_reservation, reserve_budget
from career_intelligence.persistence.sqlite import StorageError
from career_intelligence.providers.contracts import BudgetExhaustedError, BudgetUnavailableError
from career_intelligence.shared.hashing import canonical_hash
from career_intelligence.shared.inference_budget import BudgetCharge, BudgetReport
from career_intelligence.shared.provider_usage import ProviderUsage


class PersistentBudgetGate:
    def __init__(self, path, policy: InferenceBudgetPolicy, kind, *, clock=None):
        self.path = path
        self.policy = InferenceBudgetPolicy.model_validate(policy.model_dump())
        self.kind = kind
        self.clock = clock or (lambda: datetime.now(UTC))
        self.used = False
        self.report = BudgetReport(
            window_id=self.policy.window_id,
            policy_sha256=canonical_hash(self.policy.model_dump(mode="json")),
        )

    def reserve(self, request):
        if self.used:
            raise BudgetUnavailableError("Inference budget gate has already been used")
        self.used = True
        try:
            charge = BudgetCharge(
                kind=self.kind,
                request_sha256=canonical_hash(asdict(request)),
                output_tokens=request.max_output_tokens,
            )
        except (ValueError, TypeError):
            self.report = self.report.model_copy(
                update={"state": "unavailable", "reason": "invalid_request"}
            )
            raise BudgetUnavailableError("Invalid inference budget request") from None
        try:
            reservation, reason, usage = reserve_budget(
                self.path,
                self.policy,
                charge,
                reserved_at=self.clock(),
            )
        except StorageError:
            self.report = self.report.model_copy(
                update={"state": "unavailable", "reason": "storage_error"}
            )
            raise BudgetUnavailableError("Cannot reserve inference budget") from None
        if reservation is None:
            state = "unavailable" if reason == "policy_mismatch" else "exhausted"
            self.report = self.report.model_copy(
                update={"state": state, "reason": reason, "usage": usage}
            )
            error = BudgetUnavailableError if state == "unavailable" else BudgetExhaustedError
            raise error("Inference budget does not permit this attempt")
        self.report = self.report.model_copy(
            update={
                "state": "reserved",
                "reservation_id": reservation,
                "reserved_output_tokens": charge.output_tokens,
                "usage": usage,
            }
        )

    def finish(self, outcome, usage: ProviderUsage | None = None):
        if self.report.state != "reserved":
            return
        usage = ProviderUsage.model_validate(usage.model_dump()) if usage is not None else None
        self.report = self.report.model_copy(
            update={
                "provider_usage": usage,
                "actual_input_tokens": usage.input_tokens if usage else None,
                "actual_output_tokens": usage.output_tokens if usage else None,
                "output_cap_exceeded": usage.output_tokens > self.report.reserved_output_tokens
                if usage and usage.output_tokens is not None
                else None,
            }
        )
        try:
            finish_reservation(
                self.path,
                self.policy.window_id,
                self.report.reservation_id,
                outcome,
                finished_at=self.clock(),
                usage=usage,
            )
        except StorageError:
            self.report = self.report.model_copy(
                update={"state": "recording_failed", "reason": "storage_error"}
            )
            return
        self.report = self.report.model_copy(update={"state": outcome})
