"""Erros tipados e códigos canônicos de governança do AI Engineering Core."""

from enum import StrEnum
from typing import Any


class GovernanceErrorCode(StrEnum):
    """Códigos determinísticos para falhas de contexto, cota, dados, IA e decisão."""

    MISSING_EXECUTION_CONTEXT = "MISSING_EXECUTION_CONTEXT"
    INVALID_EXECUTION_CONTEXT = "INVALID_EXECUTION_CONTEXT"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    QUOTA_STORE_UNAVAILABLE = "QUOTA_STORE_UNAVAILABLE"
    QUOTA_BUDGET_NOT_CONFIGURED = "QUOTA_BUDGET_NOT_CONFIGURED"
    TENANT_ISOLATION_VIOLATION = "TENANT_ISOLATION_VIOLATION"
    DATA_VALIDATION_ERROR = "DATA_VALIDATION_ERROR"
    MODEL_GATEWAY_ERROR = "MODEL_GATEWAY_ERROR"
    MODEL_PROVIDER_UNAVAILABLE = "MODEL_PROVIDER_UNAVAILABLE"
    STRUCTURED_OUTPUT_VALIDATION_ERROR = "STRUCTURED_OUTPUT_VALIDATION_ERROR"
    DECISION_POLICY_ERROR = "DECISION_POLICY_ERROR"
    DOCUMENT_EXTRACTION_ERROR = "DOCUMENT_EXTRACTION_ERROR"
    KNOWLEDGE_RETRIEVAL_ERROR = "KNOWLEDGE_RETRIEVAL_ERROR"
    ML_INFERENCE_ERROR = "ML_INFERENCE_ERROR"
    WORKFLOW_EXECUTION_ERROR = "WORKFLOW_EXECUTION_ERROR"
    CONTROL_CENTER_ERROR = "CONTROL_CENTER_ERROR"


class CoreGovernanceError(Exception):
    """Exceção base para violações de governança, contexto, cota ou isolamento."""

    def __init__(
        self,
        code: GovernanceErrorCode,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details: dict[str, Any] = dict(details) if details else {}


class MissingExecutionContextError(CoreGovernanceError):
    """Lançada quando uma operação exige ExecutionContext ativo, mas nenhum está vinculado."""

    def __init__(
        self,
        message: str = "Nenhum ExecutionContext ativo no escopo atual.",
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            GovernanceErrorCode.MISSING_EXECUTION_CONTEXT,
            message,
            details=details,
        )


class QuotaExceededError(CoreGovernanceError):
    """Lançada pelo QuotaGuard em modo fail-closed quando o orçamento não autoriza a operação."""

    def __init__(
        self,
        message: str,
        *,
        code: GovernanceErrorCode = GovernanceErrorCode.QUOTA_EXCEEDED,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code, message, details=details)


class TenantIsolationError(CoreGovernanceError):
    """Lançada quando há divergência de app_id ou tenant_id no escopo de execução."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            GovernanceErrorCode.TENANT_ISOLATION_VIOLATION,
            message,
            details=details,
        )


class DataValidationError(CoreGovernanceError):
    """Lançada pelo data_engine quando payload viola limites ou invariantes de schema."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            GovernanceErrorCode.DATA_VALIDATION_ERROR,
            message,
            details=details,
        )


class ModelGatewayError(CoreGovernanceError):
    """Lançada pelo ai_engine quando o provedor falha ou está indisponível (fail-closed)."""

    def __init__(
        self,
        message: str,
        *,
        code: GovernanceErrorCode = GovernanceErrorCode.MODEL_GATEWAY_ERROR,
        transient: bool = False,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(code, message, details=details)
        self.transient = transient


class StructuredOutputValidationError(ModelGatewayError):
    """Lançada quando a resposta do modelo falha na validação estrita Pydantic v2."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code=GovernanceErrorCode.STRUCTURED_OUTPUT_VALIDATION_ERROR,
            transient=False,
            details=details,
        )


class DecisionPolicyError(CoreGovernanceError):
    """Lançada pelo decision_engine em falhas determinísticas de política ou cálculo."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            GovernanceErrorCode.DECISION_POLICY_ERROR,
            message,
            details=details,
        )


class DocumentExtractionError(CoreGovernanceError):
    """Lançada pelo document_engine quando o documento é inválido, corrompido ou ilegível."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            GovernanceErrorCode.DOCUMENT_EXTRACTION_ERROR,
            message,
            details=details,
        )


class KnowledgeRetrievalError(CoreGovernanceError):
    """Lançada pelo knowledge_engine em falhas de recuperação ou citação inválida."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            GovernanceErrorCode.KNOWLEDGE_RETRIEVAL_ERROR,
            message,
            details=details,
        )


class MLInferenceError(CoreGovernanceError):
    """Lançada pelo ml_engine quando features, modelo ou artefatos são inválidos."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            GovernanceErrorCode.ML_INFERENCE_ERROR,
            message,
            details=details,
        )


class WorkflowExecutionError(CoreGovernanceError):
    """Lançada pelo orchestration_engine em falhas de definição ou execução de workflow."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            GovernanceErrorCode.WORKFLOW_EXECUTION_ERROR,
            message,
            details=details,
        )


class ControlCenterError(CoreGovernanceError):
    """Lançada pelo control_center em falhas de manifesto ou consulta fora de escopo."""

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            GovernanceErrorCode.CONTROL_CENTER_ERROR,
            message,
            details=details,
        )


__all__ = [
    "ControlCenterError",
    "CoreGovernanceError",
    "DataValidationError",
    "DecisionPolicyError",
    "DocumentExtractionError",
    "GovernanceErrorCode",
    "KnowledgeRetrievalError",
    "MLInferenceError",
    "MissingExecutionContextError",
    "ModelGatewayError",
    "QuotaExceededError",
    "StructuredOutputValidationError",
    "TenantIsolationError",
    "WorkflowExecutionError",
]
