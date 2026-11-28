"""Erros tipados e códigos canônicos de governança do AI Engineering Core."""

from enum import StrEnum
from typing import Any


class GovernanceErrorCode(StrEnum):
    """Códigos determinísticos para falhas de contexto, cota e isolamento."""

    MISSING_EXECUTION_CONTEXT = "MISSING_EXECUTION_CONTEXT"
    INVALID_EXECUTION_CONTEXT = "INVALID_EXECUTION_CONTEXT"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    QUOTA_STORE_UNAVAILABLE = "QUOTA_STORE_UNAVAILABLE"
    QUOTA_BUDGET_NOT_CONFIGURED = "QUOTA_BUDGET_NOT_CONFIGURED"
    TENANT_ISOLATION_VIOLATION = "TENANT_ISOLATION_VIOLATION"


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


__all__ = [
    "CoreGovernanceError",
    "GovernanceErrorCode",
    "MissingExecutionContextError",
    "QuotaExceededError",
    "TenantIsolationError",
]
