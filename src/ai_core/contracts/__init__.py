"""Shared Contracts Kernel — DTOs Pydantic v2, enums e erros tipados do AI Eng Core."""

from ai_core.contracts.ai import (
    ModelInferenceCandidate,
    ModelInferenceRequest,
    ModelUsageMetrics,
    PromptSpec,
)
from ai_core.contracts.audit import AuditEvent, AuditOutcome
from ai_core.contracts.context import Environment, ExecutionContext, LLMMode, generate_trace_id
from ai_core.contracts.data import (
    DataPayloadContract,
    DataSourceType,
    MaskingReport,
    NormalizedDataContract,
)
from ai_core.contracts.decision import (
    AuditedDecisionContract,
    DecisionPolicy,
    DecisionStatus,
    RuleEvaluation,
    RuleSeverity,
)
from ai_core.contracts.errors import (
    CoreGovernanceError,
    DataValidationError,
    DecisionPolicyError,
    GovernanceErrorCode,
    MissingExecutionContextError,
    ModelGatewayError,
    QuotaExceededError,
    StructuredOutputValidationError,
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
    "AuditedDecisionContract",
    "CoreGovernanceError",
    "DataPayloadContract",
    "DataSourceType",
    "DataValidationError",
    "DecisionPolicy",
    "DecisionPolicyError",
    "DecisionStatus",
    "Environment",
    "ExecutionContext",
    "GovernanceErrorCode",
    "LLMMode",
    "MaskingReport",
    "MissingExecutionContextError",
    "ModelGatewayError",
    "ModelInferenceCandidate",
    "ModelInferenceRequest",
    "ModelUsageMetrics",
    "NormalizedDataContract",
    "PromptSpec",
    "QuotaBudget",
    "QuotaCheckRequest",
    "QuotaCheckResult",
    "QuotaExceededError",
    "QuotaResource",
    "QuotaScope",
    "QuotaWindow",
    "RuleEvaluation",
    "RuleSeverity",
    "StructuredOutputValidationError",
    "TenantIsolationError",
    "generate_trace_id",
]
