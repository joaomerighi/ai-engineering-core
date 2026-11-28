"""Logging JSON estruturado com redação automática de PII e proteção contra Log Injection."""

import logging
import re
import sys
from collections.abc import MutableMapping
from typing import Any, TextIO

import structlog

from ai_core.contracts.audit import AuditEvent
from ai_core.governance_engine.context import get_optional_execution_context

REDACTED_PII = "[REDACTED_PII]"

_SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "access_token",
        "api_key",
        "apikey",
        "auth",
        "auth_header",
        "authorization",
        "card_number",
        "celular",
        "chave_pix",
        "cnpj",
        "conta_bancaria",
        "conta_destino",
        "conta_origem",
        "cpf",
        "credit_card",
        "email",
        "nome_paciente",
        "passwd",
        "password",
        "patient_name",
        "phone",
        "private_key",
        "refresh_token",
        "secret",
        "secret_key",
        "ssn",
        "telefone",
        "token",
    }
)

_SAFE_TELEMETRY_KEYS: frozenset[str] = frozenset(
    {
        "estimated_tokens",
        "max_output_tokens",
        "tokens_in",
        "tokens_out",
    }
)

_SENSITIVE_KEY_FRAGMENTS: tuple[str, ...] = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "private_key",
    "authorization",
)

_INLINE_PII_PATTERNS: tuple[re.Pattern[str], ...] = (
    # CPF formatado (XXX.XXX.XXX-XX)
    re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"),
    # CPF sem pontuação quando explicitamente rotulado
    re.compile(r"(?i)\bcpf\s*[:=-]?\s*\d{11}\b"),
    # CNPJ formatado (XX.XXX.XXX/XXXX-XX)
    re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b"),
    # Endereços de e-mail
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    # Tokens Bearer e JWTs
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._\-~+/]+=*"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    # Chaves comuns de provedores (Google AI Studio, OpenAI, GitHub)
    re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    # Telefones formatados (+55 11 99999-9999, (11) 99999-9999)
    re.compile(r"(?<!\w)(?:\+\d{1,3}[\s-]?)?(?:\(\d{2,3}\)\s?|\d{2}[\s-])\d{4,5}-\d{4}\b"),
)

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
_LINE_BREAK_RE = re.compile(r"(?:\r\n|\r|\n|\u2028|\u2029)+")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")


def _is_sensitive_key(key: str | None) -> bool:
    if not key:
        return False
    normalized = key.strip().lower()
    if normalized in _SAFE_TELEMETRY_KEYS:
        return False
    if normalized in _SENSITIVE_KEYS:
        return True
    return any(fragment in normalized for fragment in _SENSITIVE_KEY_FRAGMENTS)


def scrub_pii_string(text: str) -> str:
    """Substitui padrões inline de PII e credenciais por marcador determinístico."""
    scrubbed = text
    for pattern in _INLINE_PII_PATTERNS:
        scrubbed = pattern.sub(REDACTED_PII, scrubbed)
    return scrubbed


def redact_pii(value: Any, *, key: str | None = None) -> Any:
    """Redige recursivamente chaves sensíveis e padrões de PII em estruturas arbitrárias."""
    if _is_sensitive_key(key):
        return REDACTED_PII
    if isinstance(value, str):
        return scrub_pii_string(value)
    if isinstance(value, dict):
        return {k: redact_pii(v, key=str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact_pii(item) for item in value]
    if isinstance(value, tuple):
        return [redact_pii(item) for item in value]
    return value


def sanitize_log_string(text: str) -> str:
    """Neutraliza quebras de linha, sequências ANSI e caracteres de controle (RT-LOG-INJECTION)."""
    cleaned = _ANSI_ESCAPE_RE.sub("", text)
    cleaned = _LINE_BREAK_RE.sub(" ", cleaned)
    cleaned = _CONTROL_CHAR_RE.sub("", cleaned)
    return cleaned


def sanitize_for_logging(value: Any) -> Any:
    """Sanitiza recursivamente chaves e valores para garantir JSON íntegro em linha única."""
    if isinstance(value, str):
        return sanitize_log_string(value)
    if isinstance(value, dict):
        return {
            (sanitize_log_string(k) if isinstance(k, str) else k): sanitize_for_logging(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [sanitize_for_logging(item) for item in value]
    if isinstance(value, tuple):
        return [sanitize_for_logging(item) for item in value]
    return value


def _inject_execution_context(
    _logger: Any,
    _method_name: str,
    event_dict: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    ctx = get_optional_execution_context()
    if ctx is None:
        event_dict.setdefault("app_id", "unbound")
        event_dict.setdefault("tenant_id", "unbound")
        event_dict.setdefault("trace_id", "unbound")
        return event_dict

    # Sobrescreve campos reservados para impedir spoofing de contexto via kwargs de log.
    event_dict["app_id"] = ctx.app_id
    event_dict["tenant_id"] = ctx.tenant_id
    event_dict["trace_id"] = ctx.trace_id
    event_dict["environment"] = ctx.environment.value
    event_dict["llm_mode"] = ctx.llm_mode.value
    return event_dict


def _redact_pii_processor(
    _logger: Any,
    _method_name: str,
    event_dict: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    return {k: redact_pii(v, key=str(k)) for k, v in event_dict.items()}


def _sanitize_log_injection_processor(
    _logger: Any,
    _method_name: str,
    event_dict: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    return sanitize_for_logging(dict(event_dict))


def get_logger(
    component: str,
    *,
    stream: TextIO | None = None,
    min_level: int = logging.INFO,
) -> structlog.typing.FilteringBoundLogger:
    """Cria logger estruturado JSON isolado com contexto, redação de PII e anti-log-injection."""
    target_stream = stream if stream is not None else sys.stdout
    processors: list[structlog.typing.Processor] = [
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _inject_execution_context,
        # Sanitiza quebras de linha e caracteres de controle ANTES da redação de PII
        # para impedir evasão de regex/chaves via inserção de \x00 ou ANSI.
        _sanitize_log_injection_processor,
        _redact_pii_processor,
        structlog.processors.JSONRenderer(sort_keys=True, ensure_ascii=False),
    ]
    return structlog.wrap_logger(
        structlog.PrintLogger(file=target_stream),
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(min_level),
        context_class=dict,
    ).bind(component=component)


def emit_audit_event(
    logger: structlog.typing.FilteringBoundLogger,
    event: AuditEvent,
) -> None:
    """Emite um AuditEvent estruturado garantindo sanitização e preservação do traço."""
    payload = {
        "audit_event": event.event_type,
        "audit_app_id": event.app_id,
        "audit_tenant_id": event.tenant_id,
        "audit_trace_id": event.trace_id,
        "audit_component": event.component,
        "outcome": event.outcome.value,
        "reason": event.reason,
        "metadata": event.metadata,
        "audit_timestamp": event.timestamp.isoformat(),
    }
    if event.outcome.value == "denied":
        logger.warning("governance_audit_event", **payload)
    elif event.outcome.value == "error":
        logger.error("governance_audit_event", **payload)
    else:
        logger.info("governance_audit_event", **payload)


__all__ = [
    "REDACTED_PII",
    "emit_audit_event",
    "get_logger",
    "redact_pii",
    "sanitize_for_logging",
    "sanitize_log_string",
    "scrub_pii_string",
]
