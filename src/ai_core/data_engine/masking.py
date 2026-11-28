"""Mascaramento determinístico prévio LGPD/PII antes da camada de IA."""

import re
from decimal import Decimal
from typing import Any

from ai_core.contracts import MaskingReport
from ai_core.governance_engine import REDACTED_PII, sanitize_log_string, scrub_pii_string

_LGPD_SENSITIVE_KEYS: frozenset[str] = frozenset(
    {
        "access_token",
        "agencia",
        "api_key",
        "apikey",
        "auth",
        "auth_header",
        "authorization",
        "card_number",
        "celular",
        "chave_pix",
        "cnh",
        "cnpj",
        "cns",
        "conta",
        "conta_bancaria",
        "conta_destino",
        "conta_origem",
        "cpf",
        "credit_card",
        "crm",
        "data_nascimento",
        "email",
        "endereco",
        "nome",
        "nome_completo",
        "nome_paciente",
        "passwd",
        "password",
        "patient_name",
        "phone",
        "pix_key",
        "private_key",
        "refresh_token",
        "rg",
        "secret",
        "secret_key",
        "ssn",
        "telefone",
        "token",
    }
)

_LGPD_KEY_FRAGMENTS: tuple[str, ...] = (
    "password",
    "passwd",
    "secret",
    "token",
    "api_key",
    "apikey",
    "private_key",
    "authorization",
    "cpf",
    "cnpj",
    "patient_name",
    "chave_pix",
)

_EXTRA_LGPD_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("cpf_raw_labeled", re.compile(r"(?i)\bcpf\s*[:=-]?\s*\d{11}\b")),
    ("pix_uuid", re.compile(r"(?i)\bpix\s*[:=-]?\s*[0-9a-f-]{32,36}\b")),
)


def _match_sensitive_key(key: str | None) -> str | None:
    if not key:
        return None
    normalized = key.strip().lower()
    if normalized in _LGPD_SENSITIVE_KEYS:
        return normalized
    for fragment in _LGPD_KEY_FRAGMENTS:
        if fragment in normalized:
            return fragment
    return None


def _normalize_scalar(value: Any) -> Any:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Decimal):
        return str(value)
    return value


def _mask_value(
    value: Any,
    *,
    key: str | None,
    categories: set[str],
    counter: list[int],
    lowercase_keys: bool,
) -> Any:
    matched_key = _match_sensitive_key(key)
    if matched_key is not None:
        categories.add(f"key:{matched_key}")
        counter[0] += 1
        return REDACTED_PII

    if isinstance(value, str):
        cleaned = sanitize_log_string(value).strip()
        scrubbed = scrub_pii_string(cleaned)
        for label, pattern in _EXTRA_LGPD_PATTERNS:
            if pattern.search(scrubbed):
                scrubbed = pattern.sub(REDACTED_PII, scrubbed)
                categories.add(f"pattern:{label}")
        if scrubbed != cleaned:
            categories.add("inline_pii")
            counter[0] += 1
        return scrubbed

    if isinstance(value, dict):
        normalized_dict: dict[str, Any] = {}
        for raw_k in sorted(value.keys(), key=lambda item: str(item)):
            str_k = sanitize_log_string(str(raw_k)).strip()
            target_k = str_k.lower() if lowercase_keys else str_k
            normalized_dict[target_k] = _mask_value(
                value[raw_k],
                key=target_k,
                categories=categories,
                counter=counter,
                lowercase_keys=lowercase_keys,
            )
        return normalized_dict

    if isinstance(value, list | tuple):
        return [
            _mask_value(
                item,
                key=None,
                categories=categories,
                counter=counter,
                lowercase_keys=lowercase_keys,
            )
            for item in value
        ]

    return _normalize_scalar(value)


def mask_records(
    records: list[dict[str, Any]],
    *,
    lowercase_keys: bool = True,
) -> tuple[list[dict[str, Any]], MaskingReport]:
    """Normaliza chaves e aplica mascaramento LGPD/PII determinístico em registros."""
    categories: set[str] = set()
    counter = [0]
    masked_records = [
        _mask_value(
            record,
            key=None,
            categories=categories,
            counter=counter,
            lowercase_keys=lowercase_keys,
        )
        for record in records
    ]
    report = MaskingReport(
        masked_fields_count=counter[0],
        redacted_categories=tuple(sorted(categories)),
        masking_applied=counter[0] > 0,
    )
    return masked_records, report


__all__ = ["mask_records"]
