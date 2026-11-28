"""Shared Contracts Kernel — DTOs Pydantic v2, enums e erros tipados do AI Eng Core."""

from ai_core.contracts.audit import AuditEvent, AuditOutcome
from ai_core.contracts.context import Environment, ExecutionContext, LLMMode, generate_trace_id
from ai_core.contracts.errors import (
    CoreGovernanceError,
    GovernanceErrorCode,
    MissingExecutionContextError,
    QuotaExceededError,
    TenantIsolationError,
)
from ai_core.contracts.quota import (
    QuotaBudget,
    QuotaCheckRequest,
    QuotaCheckResult,
    QuotaResource,
    QuotaScope,
    QuotaWindow,
)

__all__ = [
    "AuditEvent",
    "AuditOutcome",
    "CoreGovernanceError",
    "Environment",
    "ExecutionContext",
    "GovernanceErrorCode",
    "LLMMode",
    "MissingExecutionContextError",
    "QuotaBudget",
    "QuotaCheckRequest",
    "QuotaCheckResult",
    "QuotaExceededError",
    "QuotaResource",
    "QuotaScope",
    "QuotaWindow",
    "TenantIsolationError",
    "generate_trace_id",
]
